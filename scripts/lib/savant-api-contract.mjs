// The contract numbers for the AI connector (api/_value.js): what NBA Savant's Value tab shows, one small file a season.
//
//   dist/savant-api/contract/v1/meta.json              the seasons, the stats, and what every number means
//   dist/savant-api/contract/v1/seasons/<season>.json  each paid player: pay, worth, and every per-$1M stat: his total (t), its
//                                                     percentile against the ~40 closest salaries (p) and all of them (l), and
//                                                     the share of his season its table covers where that is not all (cover), and
//                                                     whose total is close, not exact, because the card's rate is rounded (rough)
//   dist/savant-api/contract/v1/worth/<season>.json    one line a player: worth, a 3-year deal and the whole contract, for his card and savant_query
//   dist/savant-api/contract/v1/deals.json             what a new deal of 1 to 5 years is worth, for the season under way
//   dist/savant-api/contract/v1/whole.json             every season left on each contract, extensions and options counted
//
// Nothing is worked out in a new way. The numbers are the page's own public/savant-paid.js, run at build time on the files
// the tab reads (lab-contracts.mjs openMoney), and the words are public/savant-paid-guide.js, which the tab and WCE Lab show
// too. So an assistant, the card and the Lab give the same number and the same meaning.
//
//   - A season held back by the nightly gate (contract_value/gate.py) has salaries and a reason, and no worth or per $1M.
//   - A salary under a full season's minimum has no worth and no per-$1M number.
//   - A man who was paid and never played counts in the pools; he has no row, because he has no card that season.
//
// tools/savant-paid/connector.mjs holds the files, and what the connector says from them, to the Python second calculation.

import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gzipSync } from 'node:zlib'
import '../../public/savant-paid.js'
import '../../public/savant-paid-guide.js'
import { openMoney } from './lab-contracts.mjs'
import { readPageConfig } from './savant-api.mjs'

const SP = globalThis.SavantPaid, GUIDE = globalThis.SavantPaidGuide
export const CONTRACT_BASE = 'savant-api/contract/v1'
export const YEARS = [1, 2, 3, 4, 5]
const HELD = 'These numbers failed a check overnight, so they are held back until they pass. Salaries are not affected.'
const sig = (x) => (x == null ? null : x === 0 ? 0 : +x.toPrecision(5))
const below = (a, v) => { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < v) lo = m + 1; else hi = m } return lo }
const upTo = (a, v) => { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] <= v) lo = m + 1; else hi = m } return lo }
// SavantPaid.pctOf against everyone but him, from one sorted list: the same answer without reading the league again for every player
const amongRest = (v, sorted) => {
  const n = sorted.length - 1, lo = below(sorted, v), eq = upTo(sorted, v) - lo - 1
  return n < 10 ? null : Math.max(1, Math.min(99, Math.round((100 * (lo + eq / 2)) / n)))
}

/* `only`: these seasons and no others (tests). */
export function buildContractApi({ publicDir, html, only = null }) {
  const config = readPageConfig(html), M = openMoney({ publicDir, config }), { model, fore, now } = M
  const metrics = config.cfg.metrics, labelOf = (k) => metrics.find((m) => m.key === k)?.label || k
  const stats = M.paidStats.map((m) => ({ key: m.key, card: m.label, group: m.group, ...GUIDE.per(m.key, { label: m.label, what: config.explain[m.key]?.what, first: m.first || m.since }) }))
  const seasons = {}, oldest = new Map()
  for (const s of [...M.DATA.seasons].sort()) for (const p of M.rowsOf(s)) if (!oldest.has(String(p.id))) oldest.set(String(p.id), s)
  for (const s of only || M.DATA.seasons) {
    const sal = M.salaries(s)
    if (!sal || !Object.keys(sal.players).length) continue
    const live = s === now, held = M.held(s), S = held ? null : M.seasonOf(s), rows = M.rowsOf(s).filter((p) => sal.players[p.id]?.[0] > 0)
    const doc = { schema: 1, season: s, cap: sal.cap, in_progress: S ? S.live : live, through: live ? M.DATA.current.through || null : null, team_games: S && S.live ? S.through : null, floor: Math.round(model.floor * sal.cap), held: held ? HELD : null,
      ranked: !!(S && S.ranks), salaries: S ? S.pool.length : null, priced: !!(S && S.ranks && S.price && S.pool.some((r) => r.worth != null)), too_early: !!(S && S.early), past: (S && S.past) || null, players: [], per: {} }
    const dollars = (share) => (share == null ? null : Math.round(share * sal.cap))
    const contractOf = (id) => { const f = path.join(publicDir, 'contracts', 'p', id + '.json'), c = live && existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : null; return c && c.season === s ? c.current : null }
    for (const p of rows) {
      const con = contractOf(p.id), kind = SP.kindOf(model, s, p.id, con && con.type, oldest.get(String(p.id)))
      const r = S?.rows[p.id], ok = r && r.pay >= model.floor, w = ok && r.worth != null
      const both = w && r.mix && r.mix[0] < 1
      doc.players.push({ id: String(p.id), name: p.name, team: p.team, pos: M.posOf(p), salary: sal.players[p.id][0], games: r ? r.gp : null, of: r ? r.g : null, ...(r && S.live ? { paid: Math.round(r.paid) } : {}), ...(con && con.salary ? { left: [con.years_left, con.dollars_left] } : {}),
        ...(kind ? { deal: kind } : {}),
        ...(w ? { worth: dollars(r.worth), worthvorp: dollars(r.worthVorp), worthnow: dollars((r.alone || r).worth), ...(r.full != null ? { worthfull: dollars(r.full), ...(r.fullLow ? { worthfull_low: true } : {}) } : {}), surplus: dollars(r.worth - r.pay), rank: r.rank, ...(r.likely ? { likely: r.likely.map(dollars) } : {}), reading: SP.reading(r, model, S.live), miss: dollars(SP.usualMiss(r.worth, model, S.live)) } : {}),
        ...(w && r.title ? { titleodds: +(100 * r.title.odds).toFixed(2), title: [r.title.rank, r.title.of, +r.title.minutes.toFixed(1), Math.round(100 * r.title.base), +(100 * r.title.lo).toFixed(1), +(100 * r.title.hi).toFixed(1)] } : {}),
        // points added per game, his place (none under 800 minutes), of how many, minutes a game, and the likely range
        ...(w && r.level ? { addpg: +r.level.game.toFixed(2), level: [r.level.rank ?? null, r.level.of ?? null, +r.level.minutes.toFixed(1), +r.level.lo.toFixed(2), +r.level.hi.toFixed(2)] } : {}),
        // his own team this season: what he adds to its title chance, then the chance now, without him, the likely range, his place, of how many, the day he is due; a man out for the season has only the chance
        ...(w && r.home ? { homeodds: r.home.gone ? null : +(100 * r.home.odds).toFixed(2), home: r.home.gone ? [+(100 * r.home.now).toFixed(1)] : [...[r.home.now, r.home.without, r.home.lo, r.home.hi].map((x) => +(100 * x).toFixed(1)), r.home.rank ?? null, r.home.of ?? null, r.home.back] } : {}),
        ...(both ? { mix: r.mix.map((x) => Math.round(100 * x)) } : {}) })
    }
    // this season against others paid like him: what he gives beyond the usual, his place, of how many, and what his pay usually gets
    const year = S && S.ranks && S.pool.some((r) => r.worth != null) ? SP.oneSeason(S, live ? fore : null, 0) : null
    if (year) for (const q of doc.players) { const y = year.by[q.id]; if (y) q.yearedge = [Math.round(y.edge), y.rank, year.list.length, Math.round(y.gets)] }
    const at = new Map(S ? S.pool.map((r, i) => [r.id, i]) : []), near = S && S.ranks ? doc.players.map((q) => SP.peers(S, q.id).map((z) => at.get(z.id))) : []
    if (S && S.ranks) for (const { key } of stats) {
      const T = SP.perMillion(S, key)
      if (!T.any) continue
      const c = { t: [], p: [], l: [] }, cover = {}, rough = [], each = S.pool.map((r) => T.by[r.id].order), all = Float64Array.from(each.filter((x) => x != null)).sort()
      doc.players.forEach((q, i) => {
        const r = S.rows[q.id], x = r.pay >= model.floor && r.gp && T.by[q.id].total != null ? T.by[q.id] : null
        c.t.push(x ? sig(x.total) : null)
        c.p.push(x ? SP.pctOf(x.order, near[i].map((j) => each[j])) : null)
        c.l.push(x ? amongRest(x.order, all) : null)
        if (x && SP.rough(S, key, r.p, x.total)) rough.push(i)
        if (x && x.cover < 1) cover[i] = +x.cover.toFixed(5)
      })
      if (Object.keys(cover).length) c.cover = cover
      if (rough.length) c.rough = rough
      doc.per[key] = c
    }
    seasons[s] = doc
  }
  // a new deal: the season under way only, once the forecast is in and not held back
  let deals = null
  if (fore && fore.players && !fore.hold && !fore.wait && fore.season === now) {
    const C = fore.cap.cap, $ = Math.round
    deals = { season: fore.season, from: fore.from, cap: C, cap_season: fore.cap.season, cap_set: fore.cap.set, caps: fore.caps, cap_growth: fore.grow, players: {} }
    for (const id of Object.keys(fore.players)) {
      const p = fore.players[id]
      deals.players[id] = { years: YEARS.map((n) => { const q = SP.newDeal(fore, id, n); return [$(q.dollars), $(q.from), $(q.to)] }), ...(p.well ? { well: YEARS.map((n) => $(SP.newDeal(fore, id, n, true).dollars)) } : {}), seasons: p.w.map((w, i) => [$(w * fore.caps[i]), p.m[i], p.l[i]]), age: p.age, pick: p.pick, own: p.own,
        moves: YEARS.map((n) => { const by = SP.newDeal(fore, id, n).byDollars; return Object.fromEntries(Object.keys(GUIDE.MOVES).filter((k) => by[k] != null).map((k) => [k, $(by[k])])) }) }
    }
  }
  // the whole contract: every season left on it, this one first
  let whole = null
  if (deals && fore.terms) {
    const S = M.seasonOf(now), W = SP.wholeDeals(S, fore), H = SP.wholeDeals(S, fore, true).by, $ = Math.round, part = (x) => ({ from: x.from, to: x.to, salary: $(x.salary), pay: $(x.pay), worth: $(x.worth), net: $(x.net) })
    // the label at the top of the Value tab, and the season's own where it differs
    const called = (id) => { const c = SP.call(S, fore, id, false, model); return c && !c.early ? { call: [c.label, c.size, $(c.worth), $(c.pay), c.now != null ? SP.CALLED[c.now] : null, c.whole ? 1 : 0] } : {} }
    whole = { season: now, contracts: W.list.length, caps: fore.caps, cap_growth: fore.grow, players: {} }
    for (const [id, w] of Object.entries(W.by)) whole.players[id] = w.none ? { none: w.n, ...called(id) } : { rank: w.rank, edge: $(w.edge), gets: $(w.gets), n: w.n, ...called(id), ...(w.like ? { like: [w.like.rank, w.like.of, $(w.like.lo), $(w.like.hi)] } : {}), ...(SP.thin(fore, id) ? { low: 1 } : {}), ...part(w), sure: $(w.owed), ...(w.miss ? { miss: $(w.miss), later: [$(w.later.worth), $(w.later.lo), $(w.later.hi)] } : {}), ...(w.unsure ? { unsure: w.unsure } : {}),
      // injuries ignored: worth minus pay, worth, its place, its place among the 40 paid like him, this season's worth, and 1 when he has not played and next season's stands in
      ...(H[id] && !H[id].none ? { welledge: $(H[id].edge), well: [$(H[id].net), $(H[id].worth), H[id].rank, H[id].like.rank, $(H[id].year), ...(H[id].next ? [1] : [])] } : {}),
      // eight in ten players forecast like him, each season after this one, as percents of its cap
      ...(w.years[1]?.hi != null ? { likely: w.years.slice(1).map((y) => [+(100 * y.lo / S.cap).toFixed(1), +(100 * y.hi / S.cap).toFixed(1)]) } : {}),
      ...(w.ext ? { now: part(w.now), ext: part(w.ext) } : {}), rest: +w.years[0].rest.toFixed(3), years: w.years.map((y) => [y.season, $(y.salary), +(100 * y.pay / S.cap / (y.rest || 1)).toFixed(2), +(100 * y.worth / S.cap / (y.rest || 1)).toFixed(2), $(y.counts), ...(y.who ? [y.who, +y.stays?.toFixed(3) || 0, y.due] : [])]) }
  }
  const T = model.tested, F = fore?.tested
  const meta = { schema: 1, product: 'NBA Savant, Value tab', url: 'https://wcehoops.com/nba-savant', generated: M.DATA.generated, through: M.DATA.current?.through || null, current: now, seasons: Object.keys(seasons), priced_from: model.priced_from, peers: SP.PEERS,
    rules: GUIDE.RULES.map(([name, text]) => ({ name, text })), money: GUIDE.MONEY, moves: GUIDE.MOVES, stats,
    not_per_1m: metrics.filter((m) => SP.STATS[m.key] && !SP.counts(m.key)).map((m) => ({ key: m.key, card: m.label, why: GUIDE.why(m.key, labelOf), ...(SP.STATS[m.key][0] === 'same' ? { same_as: SP.STATS[m.key][1] } : {}) })),
    tested: { worth: `On ${T.deals.toLocaleString('en-US')} negotiated contracts since 2006, the season before’s worth was within 2.5% of the cap of the new salary ${Math.round(100 * T.within)}% of the time.`,
      ...(F ? { new_deal: `On ${F.deals[0].toLocaleString('en-US')} negotiated contracts, half its first-year prices were within ${(100 * F.deals[1]).toFixed(1)}% of the cap of what the player signed for.` } : {}),
      ...(F?.span ? { whole_contract: `On ${F.span.all.contracts.toLocaleString('en-US')} past contracts (${F.span.from} to ${F.span.to}), half the forecasts of the seasons left, added up, were within ${(100 * F.span.all.said[2]).toFixed(1)}% of one season’s cap of what the players went on to be worth. Of each summer’s 10 lowest, ${Math.round(100 * F.span.each_summer.said.worst_10_below_zero)}% came out below zero.` } : {}) } }
  return { meta, seasons, deals, whole }
}

export function writeContractApi({ publicDir, dist, only = null }) {
  const out = buildContractApi({ publicDir, html: readFileSync(path.join(publicDir, 'basketball-savant.html'), 'utf8'), only })
  const files = [['meta.json', Buffer.from(JSON.stringify(out.meta))]]
  let raw = 0
  const add = (name, body) => { const b = Buffer.from(JSON.stringify(body)); raw += b.length; files.push([name + '.gz', gzipSync(b, { level: 9 })]) }
  for (const [s, body] of Object.entries(out.seasons)) add(`seasons/${s}.json`, body)
  // one line a player, for his card and savant_query: worth, by VORP, less pay, the usual miss, how to read it, a new 3-year deal and its range
  const tail = (a) => { while (a.length && a.at(-1) == null) a.pop(); return a }
  for (const [s, doc] of Object.entries(out.seasons)) {
    const deals = out.deals && out.deals.season === s ? out.deals : null, by = Object.fromEntries(doc.players.filter((q) => q.worth != null).map((q) => [q.id, [q.worth, q.worthvorp, q.surplus, q.miss, q.reading]]))
    if (deals) for (const [id, d] of Object.entries(deals.players)) by[id] = [...(by[id] || Array(5).fill(null)), ...d.years[2]]
    // then the whole contract: worth minus pay, pay, worth, its place, and the same for an extension that has not started
    if (deals && out.whole) for (const [id, w] of Object.entries(out.whole.players)) if (!w.none) by[id] = [...(by[id] || []), ...Array(8).fill(null)].slice(0, 8).concat([w.net, w.pay, w.worth, w.rank, w.to, w.ext ? w.ext.net : null])
    // and a mark when his forecast rests more on the average player than on his own play
    if (deals) for (const [id, d] of Object.entries(deals.players)) if (d.own < SP.OWN) by[id] = [...by[id], ...Array(14).fill(null)].slice(0, 14).concat([1])
    // last, championship value and points added per game (his place in it too)
    for (const q of doc.players) if (q.titleodds != null) by[q.id] = [...by[q.id], ...Array(15).fill(null)].slice(0, 15).concat([q.titleodds, q.addpg, q.level[0], q.level[3], q.level[4], q.homeodds ?? null])
    if (!Object.keys(by).length) continue
    const b = Buffer.from(JSON.stringify({ schema: 1, season: s, ...(deals ? { minimum: Math.round((doc.floor / doc.cap) * deals.cap) } : {}), players: Object.fromEntries(Object.entries(by).map(([id, a]) => [id, tail(a)])) }))
    raw += b.length; files.push([`worth/${s}.json`, b])
  }
  if (out.deals) { const b = Buffer.from(JSON.stringify({ schema: 1, ...out.deals })); raw += b.length; files.push(['deals.json', b]) }
  if (out.whole) { const b = Buffer.from(JSON.stringify({ schema: 1, ...out.whole })); raw += b.length; files.push(['whole.json', b]) }
  const root = path.join(dist, CONTRACT_BASE)
  if (existsSync(root)) rmSync(root, { recursive: true, force: true })
  for (const d of ['seasons', 'worth']) mkdirSync(path.join(root, d), { recursive: true })
  let bytes = 0
  for (const [name, buf] of files) { writeFileSync(path.join(root, name), buf); bytes += buf.length }
  return { files: files.length, raw, bytes, summary: `${Object.keys(out.seasons).length} seasons of pay and worth${out.deals ? '' : ', no new deals'}` }
}
