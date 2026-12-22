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
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { readSavantData } from './savant-merge.mjs'

const SP = globalThis.SavantPaid, SV = globalThis.SavantValue
const json = (...p) => JSON.parse(readFileSync(path.join(...p), 'utf8'))
const plain = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
const cap1 = (t) => t.charAt(0).toUpperCase() + t.slice(1)
const four = (x) => (x === 0 ? 0 : +x.toPrecision(4))
const label = (y) => `${y}-${String((y + 1) % 100).padStart(2, '0')}`

export const MONEY_GROUP = 'Contract'
const VIEW = ' The model’s view, not a verdict.'
const PAY = 'Salaries from ESPN, Basketball-Reference and Patricia Bender’s lists, compared with each other and with the CBA. The Contract tab on his card says how each one was checked.'
const FIXED = [
  ['salary', 'Salary', 'Salary', 'usd', true, '1984-85', 'What his team’s books carry for him that season.', '', PAY],
  ['capshare', 'Salary, share of the cap', 'Salary', 'pct1', true, '1984-85', 'His salary as a share of that season’s salary cap, so pay from different years can be compared.', 'Salary ÷ salary cap', PAY],
  ['yrsleft', 'Years left on his deal', 'Salary', 'num0', true, 'live', 'Seasons left on his contract, this one included. Option years count.', '', PAY],
  ['moneyleft', 'Money left on his deal', 'Salary', 'usd', true, 'live', 'Salary still to come on his contract, this season included. Option years count.', '', PAY],
  ['worth', 'Worth', 'Worth', 'usd', false, '2005-06', 'What his play would cost at the going price of a point, by Savant value. While a season is under way his last three count too, at less weight.' + VIEW, 'Minutes × the season’s price of a minute + Savant value × GM Savant’s price of a point', 'WCE Value tab (savant-paid.js)'],
  ['worthvorp', 'Worth, by VORP', 'Worth', 'usd', false, '2005-06', 'The same with VORP, a box-score rating, in place of Savant value. Where the two are far apart, trust neither alone.' + VIEW, 'Minutes × the season’s price of a minute + VORP on Savant value’s scale × the price of a point', 'WCE Value tab (savant-paid.js)'],
  ['worthnow', 'Worth, this season alone', 'Worth', 'usd', false, '2005-06', 'Worth on that season’s play and nothing before it. Early in a season it moves a lot.' + VIEW, '', 'WCE Value tab (savant-paid.js)'],
  ['surplus', 'Worth minus pay', 'Worth', 'usds', false, '2005-06', 'What his play was worth less what he was paid. Rookie and minimum deals are set by the league, so good players on them come out far ahead.' + VIEW, 'Worth − salary', 'WCE Value tab (savant-paid.js)'],
  ...[1, 2, 3, 4, 5].map((n) => ['deal' + n, n === 1 ? 'Worth next season' : `New ${n}-year deal, a year`, 'New deal', 'usd', false, 'live',
    (n === 1 ? 'What a new one-year deal from next season would be worth' : `What a new ${n}-year deal from next season would be worth, a year`) + ', on his settled stats, age, size, minutes and injuries.' + VIEW, '', 'WCE new-deal forecast (contract_value/forecast.py)']),
  ['nextmin', 'Minutes next season, forecast', 'New deal', 'num1', true, 'live', 'Minutes for each game his team plays next season, missed games and the chance he is out of the league counted.', '', 'WCE new-deal forecast (contract_value/forecast.py)'],
  ['nextlvl', 'Level next season, forecast', 'New deal', 'snum', false, 'live', 'Points per 100 possessions next season against the average player at his position.', '', 'WCE new-deal forecast (contract_value/forecast.py)'],
]
export const PRESETS = [
  { name: 'Most for the money', rank: 'surplus', cols: ['worth', 'salary', 'mpg', 'pts', 'bpm'] },
  { name: 'Worth on a new deal', rank: 'deal3', cols: ['deal1', 'salary', 'yrsleft', 'mpg', 'bpm'] },
  { name: 'Points per $1M', rank: 'pm_pts', cols: ['salary', 'pm_reb75', 'pm_ast75', 'pm_stk75', 'pm_tp3'] },
]
export const CHARTS = [['salary', 'worth', 'Whose play is worth more than his pay?'], ['moneyleft', 'deal3', 'Who has a big deal left, and what would a new one be worth?']]

/* Adds the money to NBA Savant's players, in place. `config` is readPageConfig()'s: the card's stats and position fixes. */
export function addNbaMoney({ publicDir, config, entity, files }) {
  const model = json(publicDir, 'contract-value', 'model.json'), weights = json(publicDir, 'savant-value.json')
  const foreFile = path.join(publicDir, 'contract-value', 'forecast.json'), fore = existsSync(foreFile) ? json(foreFile) : null
  const DATA = readSavantData(publicDir), now = DATA.current ? DATA.current.season : null
  const posOf = (p) => config.posFixId[p.id] || config.posFixName[plain(p.name)] || p.pos
  const rowsOf = (s) => (DATA.data[s] || { players: [] }).players
  const value = (rows) => SV.season(rows, weights, posOf)
  const paidStats = config.cfg.metrics.filter((m) => SP.counts(m.key))
  const stats = [
    ...FIXED.map(([key, name, sub, unit, ctx, since, what, formula, source]) => ({ key, label: name, group: 'con', sub, unit, lower: false, since: since === 'live' ? now || '' : since, thr: 0, ctx, ext: false, seasonOnly: true, what, formula, source, sample: '' })),
    ...paidStats.map((m) => {
      const q = SP.spec(m.key), first = m.first || m.since || ''
      return { key: 'pm_' + m.key, label: `${cap1(q.what)} per $1M`, group: 'con', sub: 'Per $1M', unit: 'per1m', lower: false, since: first > '1984-85' ? first : '1984-85', thr: 0, ctx: q.bad, ext: !!m.ext, seasonOnly: true,
        what: `${cap1(q.what)} for each $1M he was paid${q.bad ? '. More of these is not better' : ''}. While a season is under way, for each $1M paid so far.`, formula: `Season total ÷ salary in millions. The total comes from ${m.label} on his card`, source: 'WCE Value tab (savant-paid.js)', sample: '' }
    }),
  ]
  const more = {}
  for (const season of entity.seasons) {
    const d = files[`player/${season}.json.gz`], salFile = path.join(publicDir, 'contracts', 's', season + '.json')
    if (!d || !existsSync(salFile)) continue
    const live = season === now, sal = json(salFile), n = d.id.length, rows = rowsOf(season), at = new Map(d.id.map((id, i) => [id, i]))
    const own = { schema: d.schema, sport: 'nba', entity: 'player', season, v: {}, lo: {} }
    const put = (k, i, v, to = d) => { if (v != null && Number.isFinite(v)) (to.v[k] || (to.v[k] = new Array(n).fill(null)))[i] = v }
    for (const [id, [dollars]] of Object.entries(sal.players)) { const i = at.get(id); if (i != null && dollars > 0) { put('salary', i, dollars); put('capshare', i, +((100 * dollars) / sal.cap).toFixed(2)) } }
    // the More stats, laid over the card's as the page does once their file is in
    const xf = path.join(publicDir, 'savant-ext', 's', season + '.json')
    if (existsSync(xf)) {
      const x = json(xf)
      for (const p of rows) (x.players[p.id]?.season || []).forEach((c, i) => { if (c) (p.m[x.keys[i]] ||= {}).season = c[2] ? { v: c[0], n: c[1], note: c[2] } : { v: c[0], n: c[1] } })
    }
    if (live) d.id.forEach((id, i) => {
      const f = path.join(publicDir, 'contracts', 'p', id + '.json')
      const c = existsSync(f) ? json(f) : null
      if (!c || c.season !== season || !c.current || !c.current.salary) return
      put('yrsleft', i, c.current.years_left); put('moneyleft', i, c.current.dollars_left)
    })
    if (live && fore && fore.players && fore.season === season) d.id.forEach((id, i) => {
      for (const k of [1, 2, 3, 4, 5]) { const q = SP.newDeal(fore, id, k); if (q) put('deal' + k, i, Math.round(q.worth * fore.cap.cap)) }
      const p = fore.players[id]
      if (p) { put('nextmin', i, p.m[0]); put('nextlvl', i, p.l[0]) }
    })
    if (model.hold && model.hold.season === season) { for (const s of stats) if (s.sub === 'Worth' || s.sub === 'Per $1M') (d.wh ||= {})[s.key] = 'These numbers failed a check overnight, so they are held back until they pass.'; continue }
    const y = +season.slice(0, 4)
    const past = live ? { seasons: [1, 2, 3].map((i) => ({ season: label(y - i), players: rowsOf(label(y - i)) })), value, posOf } : null
    const S = SP.season({ season, players: rows, sal, model, live, value: model.seasons[season] ? value(rows) : null, past })
    if (!S.ranks) {
      d.xp = { ...d.xp, salary: d.id.map((_, i) => i), capshare: d.id.map((_, i) => i) }
      for (const s of stats) if (s.sub === 'Per $1M') (d.wh ||= {})[s.key] = `Only ${S.pool.length} salaries are on file for ${season}, too few to compare.`
      continue
    }
    const paid = S.all.map((r) => [r, at.get(r.id)]).filter(([r, i]) => i != null && r.pay >= model.floor)
    const low = (k, i, to = d) => ((to.lo ||= {})[k] ||= []).push(i)
    for (const [r, i] of paid) {
      if (r.worth == null) continue
      put('worth', i, Math.round(r.worth * S.cap)); put('worthnow', i, Math.round((r.alone || r).worth * S.cap)); put('surplus', i, Math.round((r.worth - r.pay) * S.cap))
      if (r.worthVorp != null) put('worthvorp', i, Math.round(r.worthVorp * S.cap))
      if (r.gp < 0.6 * r.g) for (const k of ['worth', 'worthnow', 'surplus', 'worthvorp']) low(k, i)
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
export const TEAM_MONEY = [
  ['payroll', 'Payroll', 'usd', '', 'Every salary the team’s books carry that season, waived players still being paid included. Blank when a salary is missing.', ''],
  ['payshare', 'Payroll, share of the cap', 'pct1', '', 'Payroll as a share of that season’s salary cap.', 'Payroll ÷ salary cap'],
  ['overtax', 'Payroll over the tax line', 'usds', '', 'Payroll, as the luxury tax counts it, minus the tax line. Below zero is room under it.', 'Payroll − tax line'],
  ['taxbill', 'Luxury tax bill', 'usd', '', 'What the team owed in luxury tax: the reported bill where there is one, else worked out from the CBA’s rates. Finished seasons only.', ''],
  ['deadcap', 'Dead money', 'usd', 'live', 'What the books still carry for players the team has waived.', ''],
  ['payperwin', 'Payroll per win', 'usd', '', 'Payroll divided by wins. While a season is under way, the part of the payroll paid so far.', 'Payroll ÷ wins'],
]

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
