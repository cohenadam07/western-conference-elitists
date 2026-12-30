// api/_value.js: what an NBA player is paid, what his play is worth, what the whole contract and a new deal are worth, and any
// stat per $1M of pay: NBA Savant's Value tab, for the AI connector (nba_contract_value).
//
// WHAT IT READS: savant-api/contract/v1 (scripts/lib/savant-api-contract.mjs), written at build time by the page's own
// public/savant-paid.js. Nothing is priced here.
//
// EVERY NUMBER GOES OUT WITH ITS MEANING. The words are public/savant-paid-guide.js, the same sentences the Value tab and
// WCE Lab show: what a number is, what to use it for, what it can't say. An assistant that has the number has the meaning
// in the same answer, so it need not guess from a label. An estimate goes out with its range or its usual miss, and the
// rules a careful reader would need for that player (a rookie deal, missed games, two methods apart) come with it.
//
//   - A stat where more is worse (turnovers) has no percentile: players who handle the ball most have the most.
//   - A salary under a full season's minimum has no worth and no per-$1M number. Blank is said, never zero.
//   - A season held back by the nightly check says so and gives salaries only.
//
// tools/savant-paid/connector.mjs holds the answers to the Python second calculation and to the page.
// Not a function itself: Vercel skips api files that start with an underscore.

import { z } from 'zod'
import { READ_ONLY, SITE, SavantError, day, makeLoader, norm, ordinal, thousands } from './_core.js'
import { loadMeta, parseSeason, resolvePlayer } from './_basketball.js'
import { nbaTeam } from './_ambiguous.js'
import '../public/savant-paid.js'

const { SavantPaid } = globalThis
const files = makeLoader('savant-api/contract/v1', { what: 'NBA contract values', maxCached: 14 })
const SOURCE = 'NBA Savant, Value tab, Western Conference Elitists (wcehoops.com)'
const URL = `${SITE}/nba-savant`
const cardUrl = (id) => `${URL}?p=${encodeURIComponent(id)}&tab=value`

// ---- how a number is written ------------------------------------------------------------------
const neg = (v, t) => (v < 0 ? '−' : '') + t
export function dollars(v) {
  if (v == null) return '—'
  const a = Math.abs(v)
  return neg(v, a >= 999.5e6 ? `$${(a / 1e9).toFixed(2)}B` : a >= 1e6 ? `$${(a / 1e6).toFixed(1)}M` : a >= 1e4 ? `$${Math.round(a / 1e3)}K` : `$${thousands(Math.round(a))}`)
}
const plus = (v) => (v > 0 ? '+' : '') + dollars(v)
const amount = (v) => { const a = Math.abs(v); return neg(v, a >= 100 ? thousands(Math.round(a)) : a >= 1 ? a.toFixed(1) : a === 0 ? '0' : a >= 0.005 ? a.toFixed(2) : a.toPrecision(1)) }
const signed = (v) => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(1)} points`
const SHOW = {
  salary: dollars, worth: dollars, worthvorp: dollars, worthnow: dollars, worthfull: dollars, titleodds: signed, homeodds: signed, addpg: signed, surplus: plus, yearnet: plus, yearedge: plus, dealedge: plus, dealedgewell: plus, moneyleft: dollars, moneysure: dollars, dealnet: plus, dealnetwell: plus, worthwell: dollars, dealworth: dollars, extnet: plus, capshare: (v) => `${v.toFixed(1)}%`, surplusrank: (v) => ordinal(v), yrsleft: String,
  deal1: dollars, deal2: dollars, deal3: dollars, deal4: dollars, deal5: dollars, nextmin: (v) => v.toFixed(1), nextlvl: (v) => (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(1), reading: String,
}
const pc = (v) => (v < 1 ? 'under 1%' : `${Math.round(v)}%`)
const cut = (t) => t.replace(/\s+The model’s view, not a verdict\.$/, '')
const DEALS = ['deal1', 'deal2', 'deal3', 'deal4', 'deal5']
const WHOLE = ['dealedge', 'dealedgewell', 'dealnet', 'dealworth', 'extnet', 'moneysure', 'dealnetwell', 'worthwell']
const READ = { gap: 'a real gap', even: 'too close to call', apart: 'the two methods disagree' }
const POS = { guard: 'Guard', g: 'Guard', wing: 'Wing', w: 'Wing', forward: 'Forward', f: 'Forward', center: 'Center', c: 'Center', big: 'Center', b: 'Center' }

// ---- the stat asked for -----------------------------------------------------------------------
const SAID = {
  value: 'worthfull', 'contract value': 'worthfull', 'market value': 'worthfull', 'fair salary': 'worthfull', 'how much is he worth': 'worthfull', 'missed games counted': 'worth', 'full season': 'worthfull', 'full season worth': 'worthfull', 'full season value': 'worthfull', 'this season alone': 'yearnet', 'best contracts this season': 'yearedge', 'worst contracts this season': 'yearedge', 'best contract this season': 'yearedge', 'worst contract this season': 'yearedge', 'this season contract': 'yearnet', surplus: 'surplus', 'worth minus pay': 'yearnet', 'this season alone, worth minus pay': 'yearnet', 'surplus value': 'yearnet', 'worth pay': 'yearnet', 'best value': 'yearnet', 'worst value': 'yearnet', bargain: 'yearnet', bargains: 'yearnet',
  best: 'addpg', 'best player': 'addpg', 'best players': 'addpg', 'how good': 'addpg', 'per game': 'addpg', 'points added': 'addpg', rating: 'addpg', level: 'addpg',
  'own team': 'homeodds', 'his team\'s title odds': 'homeodds', 'his own team\'s title chance': 'homeodds', 'team title odds': 'homeodds',
  championship: 'titleodds', championships: 'titleodds', title: 'titleodds', titles: 'titleodds', 'title odds': 'titleodds', 'title value': 'titleodds', 'title chance': 'titleodds', 'win a title': 'titleodds', 'win a championship': 'titleodds',
  'injuries ignored': 'dealnetwell', 'without injuries': 'dealnetwell', 'no injuries': 'dealnetwell', 'if healthy': 'dealnetwell', 'best contracts without injuries': 'dealedgewell', 'worst contracts without injuries': 'dealedgewell', 'best contracts injuries ignored': 'dealedgewell', 'worst contracts injuries ignored': 'dealedgewell', 'best contracts if healthy': 'dealedgewell', 'worst contracts if healthy': 'dealedgewell',
  'worth without injuries': 'worthwell', 'worth injuries ignored': 'worthwell', 'worth if healthy': 'worthwell',
  reading: 'surplus', surplusrank: 'surplus', 'cap share': 'capshare', cap_share: 'capshare', 'new deal': 'deal3', 'new contract': 'deal3', 'next contract': 'deal3', 'next deal': 'deal3', 'new extension': 'deal3', 'next extension': 'deal3', extension: 'extnet', extensions: 'extnet', 'signed extension': 'extnet', 'best contract': 'dealedge', 'best contracts': 'dealedge', 'worst contract': 'dealedge', 'worst contracts': 'dealedge', 'whole contract': 'dealnet', 'full contract': 'dealnet', 'entire contract': 'dealnet', 'contract surplus': 'dealnet', 'rest of contract': 'dealnet', 'guaranteed money': 'moneysure', guaranteed: 'moneysure', 'years left': 'yrsleft', 'money left': 'moneyleft',
}
const PER_SAID = { threes: 'tp3', 'three pointers': 'tp3', '3 pointers': 'tp3', '3pm': 'tp3', '3s': 'tp3', twos: 'tp2', 'free throws': 'ft', ftm: 'ft', 'free throw attempts': 'fta', points: 'pts', rebounds: 'reb75', assists: 'ast75', steals: 'stl', blocks: 'blk', stocks: 'stk75', turnovers: 'tov75', minutes: 'mpg', games: 'avail', dunks: 'dunk75', drives: 'drv' }
const bare = (t) => norm(t).replace(/^pm /, '').replace(/\b(per|for each|for every|a) (1 ?m(illion|il)?|million|mil|dollars?)( dollars)?( (of|in) (pay|salary))?\b/g, '').replace(/\s+/g, ' ').trim()

/** The stat a caller means: { money: key } or { per: meta's entry, note }. A stat with no such number says why. */
export function findStat(input, meta) {
  const raw = String(input).trim(), q = norm(raw), b = bare(raw), M = meta.money
  const money = M[raw.toLowerCase()] ? raw.toLowerCase() : SAID[raw.toLowerCase()] || SAID[q] || Object.keys(M).find((k) => norm(M[k].label) === q) || (/^\d$/.test((q.match(/\b([1-5]) years?\b/) || [])[1] || '') && /deal|contract/.test(q) ? 'deal' + q.match(/\b([1-5]) years?\b/)[1] : null)
  if (money) return { money: money === 'reading' || money === 'surplusrank' ? 'surplus' : money }
  const names = (m) => [m.key, m.card, m.label, m.unit].filter(Boolean).map((x) => bare(x))
  const at = (list) => list.find((m) => m.key === raw || m.key === raw.replace(/^pm_/, '')) || list.find((m) => names(m).includes(b))
  const hit = at(meta.stats) || meta.stats.find((m) => m.key === PER_SAID[b])
  if (hit) return { per: hit }
  const no = at(meta.not_per_1m)
  if (no && no.same_as) return { per: meta.stats.find((m) => m.key === no.same_as), note: `${no.card} is counted by the same thing, so this is that number.` }
  if (no) throw new SavantError(`${no.card} has no per-$1M number. ${no.why} For the stat itself use nba_leaderboard or nba_get_player_profile.`)
  const near = meta.stats.filter((m) => b && names(m).some((x) => b.split(' ').every((w) => x.includes(w))))
  if (near.length === 1) return { per: near[0] }
  throw new SavantError(`${near.length ? `"${raw}" fits ${near.length} stats` : `No contract number called "${raw}"`}. Money: ${Object.keys(M).filter((k) => !['reading', 'surplusrank'].includes(k)).join(', ')}. Per $1M of pay: ${(near.length ? near : meta.stats).slice(0, 40).map((m) => `${m.key} (${m.card})`).join('; ')}${!near.length || near.length > 40 ? '; ... (any count on his card)' : ''}.`)
}

const words = (g, short) => ({ means: cut(g.what), use: g.use, not_for: g.not, ...(short ? {} : { how: g.how }), ...(g.also ? { also: g.also } : {}) })
const moneyOf = (meta, key, value, more = {}) => ({ key, label: meta.money[key].label, value, display: SHOW[key](value), unit: meta.money[key].unit, ...more, ...words(meta.money[key]) })
const ruleOf = (meta, name) => { const r = meta.rules.find((x) => x.name === name); return r ? `${r.name}: ${r.text}` : null }
const rulesFor = (meta, names) => [...new Set(names)].map((n) => ruleOf(meta, n)).filter(Boolean)

// One stat per $1M for the player in row i, as the Value tab shows it.
function cell(file, m, i) {
  const c = file.per[m.key], q = file.players[i]
  if (!c || c.t[i] == null) return null
  const share = (c.cover && c.cover[i]) ?? 1, paid = ((q.paid ?? q.salary) * share) / 1e6, total = c.t[i]
  return { total, value: total / paid, order: SavantPaid.order(total >= 0 ? total : total / share, paid), share, rough: !!(c.rough && c.rough.includes(i)),
    similar: m.more_is_worse ? null : c.p[i], league: m.more_is_worse ? null : c.l[i] }
}
const sampleMin = (q) => Math.min(10, 0.35 * (q.of || 82))
const perRecord = (m, x, q, note) => ({
  key: m.key, label: m.label, value: +x.value.toPrecision(6), display: amount(x.value), unit: m.unit, season_total: +x.total.toPrecision(5),
  ...(m.more_is_worse ? { no_percentile: 'More is worse, and players who handle the ball most have the most, so it is not ranked.' } : { similar_pay_percentile: x.similar, league_percentile: x.league }),
  ...(q.games < sampleMin(q) ? { low_sample: true } : {}), ...(x.rough ? { rounded: 'Rebuilt from a rounded rate on his card, so it is close, not exact.' } : {}),
  ...(x.share < 1 ? { covers: `${Math.round(100 * x.share)}% of his season: the table behind it covers no more, so only that share of his pay is counted.` } : {}), ...(note ? { note } : {}), ...words(m),
})
const missing = (file, m, q) => (file.held ? file.held : !file.ranked ? `Only ${file.salaries} salaries are on file for ${file.season}, too few to compare.` : q && q.salary < file.floor ? `His salary is under a full season's minimum (${dollars(file.floor)}), so there is no per-$1M number.`
  : +file.season.slice(0, 4) < +m.since.slice(0, 4) ? `Not tracked in ${file.season}; it starts in ${m.since}.` : 'Not tracked for him that season. That is not zero.')

const asOf = (meta, file) => (file.in_progress ? file.through || day(meta.generated) : day(meta.generated))
const poolsOf = (meta, file) => ({ similar_pay: `the ${meta.peers} players paid closest to him, by ${file.season} salaries`, league: `every ${file.season} salary of ${dollars(file.floor)} or more (${file.salaries})` })

// ---- one player ---------------------------------------------------------------------------------
async function player(args, meta, season) {
  const row = await resolvePlayer(args.player, season), id = String(row.id), file = await files.load(`seasons/${season}.json`)
  const i = file.players.findIndex((p) => p.id === id), q = file.players[i], live = season === meta.current
  const ahead = (name) => (live ? files.load(name).catch((e) => { if (e.missing) return null; throw e }) : null)
  const [D, W] = await Promise.all([ahead('deals.json'), ahead('whole.json')]), deal = D && D.players[id], whole = W && W.players[id]
  if (!q && !deal) throw new SavantError(`${row.name} has no salary on file for ${season}, so there is nothing to price. That does not mean he was unpaid: two-way contracts do not count on the cap, and early seasons have gaps. Try another season, or nba_player_career for every salary on file.`)
  const s = { season, player: { id, name: row.name, team: q ? q.team : row.team, position: q ? q.pos : row.pos }, numbers: [], notes: [] }, L = [], rules = ['The model’s view']
  const add = (key, value, more) => { if (value != null) s.numbers.push(moneyOf(meta, key, value, more)) }
  const who = `${row.name}, ${season}${file.in_progress ? ' (season under way)' : ''}`
  if (q) {
    add('salary', q.salary); add('capshare', +((100 * q.salary) / file.cap).toFixed(2))
    if (q.left) { add('yrsleft', q.left[0]); add('moneyleft', q.left[1]) }
    L.push(`${who}: paid ${dollars(q.salary)}, ${((100 * q.salary) / file.cap).toFixed(1)}% of the cap${q.left && q.left[0] != null ? `, ${q.left[0]} season${q.left[0] === 1 ? '' : 's'} left${q.left[1] != null ? ` for ${dollars(q.left[1])}` : ''}, this one and options included` : ''}. ${q.games ?? '—'} of his team's ${q.of ?? '—'} games.`)
    if (q.worth != null) {
      const miss = q.miss, side = q.surplus > 0 ? 'more' : 'less'
      // the site's order (Adam, Dec 29, 2026): worth over a full season first, then that less pay
      const full = q.worthfull != null && !q.worthfull_low
      if (full) { add('worthfull', q.worthfull); add('yearnet', q.worthfull - q.salary) }
      add('worth', q.worth, { usual_miss: miss, ...(q.likely ? { likely_low: q.likely[0], likely_high: q.likely[1] } : {}) }); add('worthvorp', q.worthvorp); add('worthnow', q.worthnow); if (!full) add('worthfull', q.worthfull, { low_sample: true })
      if (q.yearedge) add('yearedge', q.yearedge[0], { rank: q.yearedge[1], of: q.yearedge[2], that_pay_usually_gets: q.yearedge[3] })
      add('surplus', q.surplus, { usual_miss: miss, reading: q.reading, reading_means: READ[q.reading] }); add('surplusrank', q.rank, { of: file.salaries })
      if (full) L.push(`Give this first. Worth over a full season: the model has him at ${dollars(q.worthfull)} on all 82 games, hurt or not, ${dollars(Math.abs(q.worthfull - q.salary))} ${q.worthfull >= q.salary ? 'more' : 'less'} than his pay.`)
      L.push(`${full ? 'With the games he has missed counted, the' : 'The'} model has his play worth ${dollars(q.worth)}${q.worthvorp != null ? ` (his box score, then what his lineups did beyond it) and ${dollars(q.worthvorp)} by VORP alone` : ''}: ${dollars(Math.abs(q.surplus))} ${side} than his pay, ${ordinal(q.rank)} of ${file.salaries} by that gap. `
        + (q.reading === 'apart' ? 'The two methods disagree about him, so give both and lean on neither.' : q.reading === 'even' ? `That is inside the model's usual miss at his level (${dollars(miss)}), so it is too close to call.` : `That is bigger than the model's usual miss at his level (${dollars(miss)}).`))
      if (q.addpg != null) {
        const [rank, of, minutes, lo, hi] = q.level, thin = rank == null || q.games < 0.6 * q.of
        add('addpg', q.addpg, { ...(rank != null ? { rank, of } : {}), minutes_a_game: minutes, likely_low: lo, likely_high: hi, ...(thin ? { low_sample: true } : {}) })
        L.push(`How good he is: ${signed(q.addpg)} a game over an average ${q.pos ? q.pos.toLowerCase() : 'player'} in the same ${Math.round(minutes)} minutes, ${rank != null ? `${ordinal(rank)} of ${of}` : 'too few minutes to rank'}; likely ${signed(lo)} to ${signed(hi)}.`)
        rules.push('Likely ranges')
      }
      if (q.titleodds != null) {
        const [rank, of, minutes, base, lo, hi] = q.title, thin = q.games < 0.6 * q.of
        add('titleodds', q.titleodds, { rank, of, playoff_minutes: minutes, contender_goes_from: base, contender_goes_to: Math.max(0, Math.round(base + q.titleodds)), likely_low: lo, likely_high: hi, ...(thin ? { low_sample: true } : {}) })
        L.push(`Championship value ${SHOW.titleodds(q.titleodds)}, ${ordinal(rank)} of ${of}: a contender with a ${base}% chance of the title would have about ${Math.max(0, Math.round(base + q.titleodds))}% with him in place of an average ${q.pos ? q.pos.toLowerCase() : 'player'}.${thin ? ' He has missed many games, so it is a low sample.' : ''}`)
        rules.push('How good, how much, and for a title')
      }
      if (q.home) {
        const [now, without, lo, hi, rank, of, back] = q.home, city = SavantPaid.CITY[q.team] || q.team, team = city[0].toUpperCase() + city.slice(1)
        if (q.homeodds == null) L.push(`WCE's own simulation gives ${team} a ${pc(now)} chance of this season's title. He is out for the season, so none of it is his.`)
        else {
          add('homeodds', q.homeodds, { ...(rank != null ? { rank, of } : {}), team_chance_now: now, team_chance_without_him: without, likely_low: lo, likely_high: hi, ...(back ? { out_until: back } : {}) })
          L.push(`His own team: WCE's own simulation gives ${team} a ${pc(now)} chance of this season's title as things stand (the Value tab's headline averages that with the betting markets), and about ${pc(without)} without him the rest of the way, so he adds ${SHOW.homeodds(q.homeodds)}${rank != null ? `, ${ordinal(rank)} of ${of}` : ''}. That depends on the team he is on; championship value does not.${back ? ` He is out now, counted from ${back}.` : ''}`)
        }
      }
      if (file.in_progress && q.mix) L.push(`That counts this season for ${q.mix[0]}% and ${file.past.map((x, k) => (q.mix[k + 1] ? `${x} for ${q.mix[k + 1]}%` : null)).filter(Boolean).join(', ')}. On this season alone it is ${dollars(q.worthnow)}.`)
      if (q.worthfull != null && !full) L.push(`Over a full season, with him and everyone else on all 82 games, he would be worth ${dollars(q.worthfull)}. He played ${q.games} of ${q.of} games, so that is a low sample.`)
      if (q.reading === 'apart') rules.push('Two methods')
      if (q.deal) { rules.push('Rookie and minimum deals'); s.player.kind_of_deal = q.deal === 'rookie' ? 'rookie scale' : 'minimum'; L.push(`He is on a ${s.player.kind_of_deal} contract, whose pay the league sets.`) }
      if (q.games < 0.8 * q.of) rules.push('Missed games')
      if (file.in_progress) rules.push('The season under way')
      rules.push('Worth looks back, a new deal looks ahead')
    } else s.notes.push(noWorth(meta, file, q))
  } else s.notes.push(`No ${season} salary is on file for him, so there is no worth or per-$1M number. A new deal is still priced.`)

  if (whole?.call) {
    const [label, size, worth, pays, now, all] = whole.call
    s.label = { label, ...(size !== label ? { size } : {}), covers: all ? 'every season left on his contract' : 'this season, over 82 games', worth_a_season: worth, paid_a_season: pays, ...(all && now ? { this_season_alone: now } : {}), ranges: 'Gap between worth and pay a season, as a share of the cap: under 2% fair value, to 5% slightly, from 10% heavily. Top and bottom 5 are by what the contract gives beyond the usual for that pay.', say: 'the model has him as' }
    L.push(`The label on his Value tab: ${label}${size !== label ? ` (${size.toLowerCase()})` : ''}. The model has him worth about ${dollars(worth)}${all ? ' a season over the contract' : ' this season, over 82 games'}, paid ${dollars(pays)}.${all && now && now !== size ? ` This season alone: ${now.toLowerCase()}.` : ''}`)
  }
  if (whole && !whole.none) {
    const w = whole, close = w.miss && Math.abs(w.net) < w.miss, part = (x) => ({ from: x.from, to: x.to, salaries: x.salary, pays: x.pay, worth: x.worth, worth_minus_pay: x.net, display: plus(x.net) })
    add('dealedge', w.edge, { rank: w.rank, of: W.contracts, that_pay_usually_gets_a_season: w.gets })
    add('dealnet', w.net, { seasons: w.n, from: w.from, to: w.to, ...(w.miss ? { usual_miss: w.miss, ...(close ? { reading_means: READ.even } : {}) } : {}) })
    add('dealworth', w.worth); add('moneysure', w.sure); if (w.ext) add('extnet', w.ext.net, { from: w.ext.from, to: w.ext.to })
    if (w.well) { add('dealedgewell', w.welledge, { rank: w.well[2], of: W.contracts }); add('dealnetwell', w.well[0]); add('worthwell', w.well[4]) }
    s.whole_contract = { dollars: 'This season’s: each season is a share of its own cap. salaries and guaranteed are what the contract says.', ...part(w), rank: w.rank, of: W.contracts, ranked_by: 'what he gives beyond his pay, less what contracts paid like his give', against_others_paid_like_him: w.edge, that_pay_usually_gets_a_season: w.gets, worth_percent_of_pay: Math.round(100 * w.worth / w.pay), ...(w.like ? { among_contracts_paid_like_his: { rank: w.like[0], of: w.like[1], pay_a_season_from: w.like[2], to: w.like[3] } } : {}), from_today: 'this season counts only for the part still to play; its percents below are at a full-season pace', missed_games_ahead: 'none forecast for anyone: seasons after this one are what he is worth when he can play', guaranteed: w.sure, ...(w.ext ? { deal_he_is_on: part(w.now), extension_not_started: part(w.ext) } : {}),
      seasons: w.years.map(([y, salary, pays, worth, counts, who, stays, owed], i) => ({ season: y, salary, pay_percent_of_cap: pays, worth_percent_of_cap: worth, ...(i && w.likely ? { likely_percent_of_cap: w.likely[i - 1] } : {}), counts_for: counts, ...(who ? { option: who === 'm' ? 'both sides must agree' : who === 'p' ? 'player option' : owed == null ? 'team option' : 'not fully guaranteed', chance_it_is_played: who === 'm' ? null : stays, ...(owed != null ? { guaranteed: owed } : {}) } : {}) })),
      ...(w.later ? { worth_after_this_season: { forecast: w.later[0], one_in_ten_under: w.later[1], one_in_ten_over: w.later[2] } } : {}), ...(w.well ? { injuries_ignored: { worth: w.well[1], worth_minus_pay: w.well[0], display: plus(w.well[0]), rank: w.well[2], of: W.contracts, this_season_worth: w.well[4], ...(w.well[5] ? { this_season_is: 'next season’s worth: he has not played this season' } : {}) } } : {}), cap_assumed: W.caps }
    if (w.n > 1) {
      L.push(`His whole contract, ${w.from} to ${w.to}: ${dollars(w.salary)} in salaries. From today on (${Math.round(100 * (w.rest ?? 1))}% of this season is left), in today’s dollars, each season as a share of its cap, that is ${dollars(w.pay)} to pay, and the model has him worth ${dollars(w.worth)} (${Math.round(100 * w.worth / w.pay)}%). With options counted: ${plus(w.net)} for his team${w.like ? `, ${ordinal(w.like[0])} of the ${w.like[1]} contracts paid most like his a season` : ''}. That much pay usually gets ${dollars(w.gets)} a season, so against others paid like him the contract is ${plus(w.edge)}, ${ordinal(w.rank)} of all ${W.contracts}.${close ? ` That is inside the usual miss over that many seasons (${dollars(w.miss)}), so it is too close to call.` : ''} Seasons after this one forecast no missed games, for him or anyone.`)
      if (w.ext) L.push(`${dollars(w.ext.pay)} of it is an extension that has not started (${w.ext.from} to ${w.ext.to}), worth ${dollars(w.ext.worth)}: ${plus(w.ext.net)}. The deal he is on: ${plus(w.now.net)}.`)
      if (w.likely) L.push(`Season by season, share of the cap, with where 8 in 10 players forecast like him landed: ${w.years.slice(1).map((y, i) => `${y[0]} pays ${y[2].toFixed(0)}%, worth ${y[3].toFixed(0)}% (${w.likely[i][0].toFixed(0)}% to ${w.likely[i][1].toFixed(0)}%)`).join('; ')}.`)
      if (w.years.some((y) => y[5])) rules.push('Options')
      rules.push('Best and worst contracts')
    }
    // a what-if, said only when it changes something: an injured man, or one asked about
    if (w.well && Math.abs(w.well[0] - w.net) >= 5e6) L.push(`What if nobody had been hurt (all 82 games for everyone this season, his usual minutes back)? ${w.n > 1 ? 'His whole contract' : 'This season'} would come to ${plus(w.well[0])}, ranking ${ordinal(w.well[2])} of ${W.contracts} for the pay, and this season's play would be worth ${dollars(w.well[4])}${w.well[5] ? ' (next season’s number: he has not played)' : ''}. That is a what-if, not the forecast.`)
    if (w.unsure) s.notes.push(`Sources disagree on whether ${dollars(w.unsure)} of his contract is guaranteed. It is counted as guaranteed.`)
  } else if (whole) s.notes.push(`He has ${whole.none} seasons left and too little NBA time lately to forecast, so his whole contract is not priced.`)

  if (deal) {
    const near = Object.keys(meta.moves).filter((k) => Math.abs(deal.moves[2][k] || 0) >= 50000).sort((a, b) => Math.abs(deal.moves[2][b]) - Math.abs(deal.moves[2][a]))
    DEALS.forEach((k, n) => add(k, deal.years[n][0], { low: deal.years[n][1], high: deal.years[n][2], range: `${low(file, D, deal.years[n][1])} to ${dollars(deal.years[n][2])}` }))
    add('nextmin', deal.seasons[0][1]); add('nextlvl', deal.seasons[0][2])
    s.new_deal = { from: D.from, cap: D.cap, cap_is: D.cap_set ? 'set' : 'projected', seasons: deal.seasons.map((x, n) => ({ season: yearOf(D.from, n), worth: x[0], minutes: x[1], level: x[2] })),
      moves_a_3_year_price: near.map((k) => ({ what: meta.moves[k][0], dollars_a_year: deal.moves[2][k], display: plus(deal.moves[2][k]), against: meta.moves[k][1] })) }
    const y = deal.years[2]
    if (deal.own < 50) { Object.assign(s.new_deal, { low_sample: true, own_play_percent: deal.own }); s.notes.push(`Low sample: his own NBA play is ${deal.own}% of the evidence behind the new deal${whole && !whole.none ? ' and the whole contract' : ''}. The rest is the average player at his position.`); rules.push('Low sample') }
    L.push(`A new 3-year deal from ${D.from} would be worth ${dollars(y[0])} a year (1 in 10 like him landed under ${low(file, D, y[1])}, 1 in 10 over ${dollars(y[2])}). One year: ${dollars(deal.years[0][0])}. Five: ${dollars(deal.years[4][0])} a year.`
      + (near.length ? ` What moves the 3-year price: ${near.map((k) => `${meta.moves[k][0].toLowerCase()} ${plus(deal.moves[2][k])}`).join(', ')} a year.` : ''))
    const max = 0.35 * D.cap
    if (y[0] > max || deal.years[0][0] > max) s.notes.push(`His new-deal price is over ${dollars(max)}: 35% of the ${D.cap_set ? '' : 'projected '}${D.cap_season} cap and the most a new contract can usually start at. So a maximum deal would cost less than the model has him worth.`)
    rules.push('Worth looks back, a new deal looks ahead')
  } else if (live) s.notes.push('No new-deal price for him: the forecast needs an NBA season on file and an active player, and it is held back when a check fails.')
  else s.notes.push(`New deals are priced in the season under way only (${meta.current}).`)

  if (args.stat) {
    s.stats = []
    for (const one of String(args.stat).split(',').map((x) => x.trim()).filter(Boolean).slice(0, 8)) {
      const f = findStat(one, meta)
      if (f.money) { if (!s.numbers.some((x) => x.key === f.money)) s.notes.push(`${meta.money[f.money].label}: no number for him in ${season}.`); continue }
      const x = q ? cell(file, f.per, i) : null
      if (!x) { s.stats.push({ key: f.per.key, label: f.per.label, value: null, why_blank: q ? missing(file, f.per, q) : 'No salary on file for him that season.', ...words(f.per) }); L.push(`${f.per.label}: none. ${s.stats.at(-1).why_blank}`); continue }
      const r = perRecord(f.per, x, q, f.note)
      s.stats.push(r)
      L.push(`${r.label}: ${r.display}${f.per.more_is_worse ? ' (more is worse; not ranked)' : ` (${x.similar == null ? 'no' : ordinal(x.similar)} percentile against players paid like him, ${x.league == null ? 'none' : ordinal(x.league)} against the league)`}, from ${amount(x.total)} in all.${r.low_sample ? ' Low sample.' : ''}${r.also ? ` ${r.also}` : ''}`)
      if (x.value < 0) rules.push('Below zero')
    }
    if (s.stats.length) rules.push('Per $1M is about volume', 'Missed games')
  }
  rules.push('Not in any of it')
  s.read_this = rulesFor(meta, rules)
  s.how_it_tested = meta.tested
  if (q && file.ranked) s.pools = poolsOf(meta, file)
  return done(s, L, meta, file, cardUrl(id))
}
const yearOf = (from, n) => { const y = +from.slice(0, 4) + n; return `${y}-${String((y + 1) % 100).padStart(2, '0')}` }
const low = (file, D, v) => { const min = (file.floor / file.cap) * D.cap; return v < min ? `the ${dollars(min)} minimum` : dollars(v) }
const noWorth = (meta, file, q) => (file.held ? file.held : q && q.salary < file.floor ? `His salary is under a full season's minimum (${dollars(file.floor)}), so worth is left out.`
  : +file.season.slice(0, 4) < +meta.priced_from.slice(0, 4) ? `Worth starts in ${meta.priced_from}; ${file.season} has salaries and per-$1M numbers only.` : file.too_early ? 'Worth starts once every team has played 10 games.' : 'No worth on file for him that season.')

// ---- a board -------------------------------------------------------------------------------------
async function board(args, meta, season) {
  const f = findStat(args.stat, meta), file = await files.load(`seasons/${season}.json`), live = season === meta.current
  const pos = args.position && norm(args.position) !== 'all' ? POS[norm(args.position).replace(/s$/, '')] : null
  if (args.position && !pos && norm(args.position) !== 'all') throw new SavantError('position is Guard, Wing, Forward, Center or All.')
  const team = args.team ? nbaTeam(args.team, season) : null, g = f.per || meta.money[f.money], rules = ['The model’s view'], notes = []
  const inPool = (q) => (!pos || q.pos === pos) && (!team || q.team === team.code)
  let rows = [], left = 0
  if (f.per) {
    if (!file.per[f.per.key]) throw new SavantError(`${f.per.label}: ${missing(file, f.per)}`)
    file.players.forEach((q, i) => {
      const x = inPool(q) ? cell(file, f.per, i) : null
      if (!x) return
      if (q.games < sampleMin(q)) { left++; return }
      rows.push({ q, order: x.order, value: +x.value.toPrecision(6), display: amount(x.value), season_total: +x.total.toPrecision(5), ...(f.per.more_is_worse ? {} : { similar_pay_percentile: x.similar, league_percentile: x.league }) })
    })
    if (left) notes.push(`${left} player${left === 1 ? '' : 's'} with fewer than ${Math.ceil(sampleMin(file.players[0] || {}))} games ${left === 1 ? 'is' : 'are'} left out.`)
    if (f.per.more_is_worse) notes.push('More is worse here, and players who handle the ball most have the most, so this is a list, not a ranking.')
    if (f.note) notes.push(f.note)
    rules.splice(0, 1, 'Per $1M is about volume', 'Stay inside one season', 'Rookie and minimum deals', 'Missed games')
    if (rows.some((r) => r.value < 0)) rules.push('Below zero')
  } else if (WHOLE.includes(f.money)) {
    if (!live) throw new SavantError(`${g.label} is worked out for the season under way only (${meta.current}). For one past season use "surplus" (worth minus pay).`)
    const W = await files.load('whole.json').catch((e) => { if (e.missing) throw new SavantError('Whole contracts are held back right now, until the season has enough games or a failed check passes. Worth and salaries still work.'); throw e })
    const known = new Map(file.players.map((q) => [q.id, q]))
    for (const [id, w] of Object.entries(W.players)) {
      const q = known.get(id), v = w.none ? null : { dealedge: w.edge, dealedgewell: w.welledge, dealnet: w.net, dealworth: w.worth, moneysure: w.sure, extnet: w.ext ? w.ext.net : null, dealnetwell: w.well ? w.well[0] : null, worthwell: w.well ? w.well[4] : null }[f.money]
      if (!q || v == null || !inPool(q)) continue
      const well = f.money === 'dealnetwell' || f.money === 'dealedgewell', x = f.money === 'extnet' ? w.ext : well ? { ...w, worth: w.well[1] } : w, one = f.money === 'worthwell'
      rows.push({ q, order: v, value: v, display: SHOW[f.money](v), ...(one ? { worth_with_injuries: q.worth ?? null, ...(w.well[5] ? { has_not_played: true } : {}) } : { pays: x.pay, worth: x.worth, from: x.from, to: x.to }), ...(well ? { with_injuries: f.money === 'dealnetwell' ? w.net : w.edge } : {}), ...(f.money === 'dealedge' ? { worth_minus_pay: w.net, that_pay_usually_gets_a_season: w.gets } : {}), ...(!one && w.ext && f.money !== 'extnet' ? { extension_counted: true } : {}), ...(w.low && f.money !== 'moneysure' ? { low_sample: true } : {}), ...(f.money === 'dealnet' && w.miss && Math.abs(v) < w.miss ? { reading_means: READ.even, reading: 'even' } : {}) })
    }
    if (!pos && !team && (f.money === 'dealnet' || f.money === 'dealedge') && rows.length < W.contracts) notes.push(`${W.contracts - rows.length} more contracts are priced, for players with no games yet this season; ask for one by name.`)
    rules.push('Best and worst contracts', 'Options', 'Rookie and minimum deals', 'Not in any of it')
  } else if (/^(deal|next)/.test(f.money)) {
    if (!live) throw new SavantError(`${g.label} is priced in the season under way only (${meta.current}).`)
    const D = await files.load('deals.json').catch((e) => { if (e.missing) throw new SavantError('New-deal prices are held back right now, until the season has enough games or a failed check passes. Worth and salaries still work.'); throw e })
    const known = new Map(file.players.map((q) => [q.id, q])), n = +f.money.slice(4) - 1
    for (const [id, d] of Object.entries(D.players)) {
      const q = known.get(id)
      if (!q || !inPool(q)) continue
      const v = f.money === 'nextmin' ? d.seasons[0][1] : f.money === 'nextlvl' ? d.seasons[0][2] : d.years[n][0]
      rows.push({ q, order: v, value: v, display: SHOW[f.money](v), ...(d.own < 50 ? { low_sample: true } : {}), ...(f.money.startsWith('deal') ? { low: d.years[n][1], high: d.years[n][2], range: `${low(file, D, d.years[n][1])} to ${dollars(d.years[n][2])}` } : {}) })
    }
    notes.push(`Each season is priced at the cap it will be played under: ${D.cap_set ? '' : 'a projected '}${dollars(D.cap)} in ${D.cap_season}, then ${(100 * D.cap_growth).toFixed(1)}% more a year. Players with no ${season} salary on file (free agents, two-way contracts) are left out of the list.`)
    rules.push('Worth looks back, a new deal looks ahead')
  } else {
    const get = { salary: (q) => q.salary, capshare: (q) => +((100 * q.salary) / file.cap).toFixed(2), yrsleft: (q) => q.left && q.left[0], moneyleft: (q) => q.left && q.left[1], worthfull: (q) => (q.worthfull_low ? null : q.worthfull), yearedge: (q) => q.yearedge && q.yearedge[0], yearnet: (q) => (q.worthfull_low || q.worthfull == null ? null : q.worthfull - q.salary) }[f.money] || ((q) => q[f.money])
    for (const q of file.players) {
      const v = inPool(q) && ((f.money !== 'addpg' && f.money !== 'homeodds') || q.level?.[0] != null) ? get(q) : null
      if (v != null) rows.push({ q, order: v, value: v, display: SHOW[f.money](v), ...(f.money === 'addpg' ? { worth: q.worth, championship_value: q.titleodds, minutes_a_game: q.level[2], low: q.level[3], high: q.level[4], range: `${signed(q.level[3])} to ${signed(q.level[4])}`, ...(q.games < 0.6 * q.of ? { low_sample: true } : {}) } : {}), ...(f.money === 'yearnet' || f.money === 'yearedge' ? { worth_over_a_full_season: q.worthfull, ...(f.money === 'yearedge' ? { that_pay_usually_gets: q.yearedge[3] } : {}), ...(q.games < 0.6 * q.of ? { low_sample: true } : {}) } : {}), ...(f.money === 'worthfull' ? { worth: q.worth, ...(q.games < 0.6 * q.of ? { low_sample: true } : {}) } : {}), ...(f.money === 'titleodds' ? { worth: q.worth, title_rank: q.title[0], low: q.title[4], high: q.title[5], ...(q.games < 0.6 * q.of ? { low_sample: true } : {}) } : {}), ...(f.money === 'homeodds' ? { championship_value: q.titleodds, team_chance_now: q.home[0], team_chance_without_him: q.home[1], low: q.home[2], high: q.home[3], ...(q.home[6] ? { out_until: q.home[6] } : {}), ...(q.games < 0.6 * q.of ? { low_sample: true } : {}) } : {}), ...(f.money === 'surplus' || f.money === 'worth' ? { usual_miss: q.miss, reading: q.reading, reading_means: READ[q.reading] } : {}) })
    }
    if (!rows.length && ['worth', 'worthvorp', 'worthnow', 'worthfull', 'surplus', 'yearnet', 'yearedge', 'titleodds', 'addpg'].includes(f.money)) throw new SavantError(noWorth(meta, file))
    if (!rows.length && f.money === 'homeodds') throw new SavantError(live ? 'Title chances are held back right now, until every team has played 10 games or a failed check passes.' : `${g.label} is for the season under way only (${meta.current}). Championship value covers past seasons.`)
    if (!rows.length && !live && /left$/.test(f.money)) throw new SavantError(`${g.label} is on file for the season under way only (${meta.current}).`)
    if (f.money === 'surplus' || f.money.startsWith('worth')) rules.push('Two methods', 'Rookie and minimum deals', 'Missed games', ...(file.in_progress ? ['The season under way'] : []), 'Worth looks back, a new deal looks ahead')
    if (f.money === 'yearnet' || f.money === 'yearedge') rules.push('Best and worst contracts', 'Rookie and minimum deals', ...(file.in_progress ? ['The season under way'] : []))
    if (['titleodds', 'addpg', 'homeodds'].includes(f.money)) rules.push('How good, how much, and for a title', 'Likely ranges', ...(f.money === 'titleodds' ? ['Missed games'] : []), ...(file.in_progress ? ['The season under way'] : []))
    if (['salary', 'capshare', 'yrsleft', 'moneyleft'].includes(f.money)) rules.splice(0, 1)
  }
  if (!rows.length) throw new SavantError(`Nobody fits: ${g.label}, ${season}${pos ? `, ${pos}s` : ''}${team ? `, ${team.name}` : ''}.`)
  const down = args.order ? args.order !== 'low' : !/\b(worst|least|lowest|fewest)\b/i.test(args.stat)
  rows.sort((a, b) => (down ? b.order - a.order : a.order - b.order) || b.q.salary - a.q.salary)
  const total = rows.length
  const players = rows.slice(0, args.top || 15).map(({ q, order, ...r }, i) => ({ rank: i + 1, id: q.id, name: q.name, team: q.team, position: q.pos, salary: q.salary, ...(q.deal ? { kind_of_deal: q.deal === 'rookie' ? 'rookie scale' : 'minimum' } : {}), ...(q.games != null ? { games: q.games } : {}), ...r }))
  if (team && team.note) notes.push(team.note)
  if (players.some((p) => p.low_sample)) rules.push('Low sample')
  const s = { season, stat: { key: f.per ? f.per.key : f.money, label: g.label, unit: g.unit, ...words(g) }, order: down ? 'most first' : 'least first', total, players, notes, read_this: rulesFor(meta, rules), ...(f.per ? { pools: poolsOf(meta, file) } : {}) }
  const L = [`${g.label}, ${season}${file.in_progress ? ' (season under way)' : ''}${pos ? `, ${pos}s` : ''}${team ? `, ${team.name}` : ''}, ${s.order}. ${total} players.`,
    ...players.map((p) => `${p.rank}. ${p.name} (${p.team}): ${p.display}${p.range ? `, range ${p.range}` : ''}${p.low_sample ? ' (low sample)' : ''}${f.per && !f.per.more_is_worse ? `, ${p.similar_pay_percentile == null ? 'no' : ordinal(p.similar_pay_percentile)} percentile against similar pay` : ''}${p.reading && p.reading !== 'gap' ? ` [${p.reading_means}]` : ''}${f.money === 'salary' ? '' : p.pays != null ? `; ${dollars(p.pays)} to pay, worth ${dollars(p.worth)}, ${p.from === p.to ? p.from : `${p.from} to ${p.to}`}${p.extension_counted ? ', extension counted' : ''}` : `; paid ${dollars(p.salary)}`}${p.kind_of_deal ? `, ${p.kind_of_deal} deal` : ''}`),
    '', `What it means: ${cut(g.what)} How: ${g.how} Use it for: ${g.use} What it can't say: ${g.not}${g.also ? ` ${g.also}` : ''}`]
  return done(s, L, meta, file, URL)
}

// ---- the guide -----------------------------------------------------------------------------------
function guide(meta) {
  const s = { season: meta.current, seasons: { salaries_and_per_1m: `${meta.seasons.at(-1)} on`, worth: `${meta.priced_from} on`, new_deals: `${meta.current} only` },
    money: Object.entries(meta.money).map(([key, g]) => ({ key, label: g.label, unit: g.unit, since: g.since === 'live' ? meta.current : g.since, ...words(g) })),
    per_1m: meta.stats.map((m) => ({ key: m.key, label: m.label, since: m.since, ...(m.more_is_worse ? { more_is_worse: true } : {}) })), what_moves_a_new_deal: Object.values(meta.moves).map(([what, against]) => ({ what, against })), how_it_tested: meta.tested, notes: [], read_this: rulesFor(meta, meta.rules.map((r) => r.name)) }
  const L = ['NBA contract numbers: what each one means.', '', ...s.money.map((g) => `${g.key} = ${g.label} (${g.unit}, ${g.since} on). ${g.means} Use it for: ${g.use} What it can't say: ${g.not_for}`), '',
    `Per $1M of pay, ${s.per_1m.length} stats (ask for one to get its meaning): ${s.per_1m.map((m) => m.key).join(', ')}.`]
  return done(s, L, meta, null, URL)
}

function done(s, L, meta, file, url) {
  Object.assign(s, { url, data_as_of: file ? asOf(meta, file) : day(meta.generated), source: SOURCE })
  if (s.notes.length) L.push('', ...s.notes)
  L.push('', 'Read this before answering:', ...s.read_this.map((r) => `- ${r}`), '', `Page: ${url}`, `Source: ${SOURCE}. Data as of ${s.data_as_of}.`)
  return { structured: s, text: L.join('\n') }
}

export async function contractValue(args) {
  const meta = await files.load('meta.json')
  if (!args.player && !args.stat) return guide(meta)
  const season = args.season ? parseSeason(args.season, await loadMeta()) : meta.current || meta.seasons[0]
  if (!meta.seasons.includes(season)) throw new SavantError(`No salaries are on file for ${season}. They start in ${meta.seasons.at(-1)}.`)
  return args.player ? player(args, meta, season) : board(args, meta, season)
}

// One line a player for a season (worth/<season>.json), or null where the season has none.
const lines = async (season) => { try { return await files.load(`worth/${season}.json`) } catch (e) { if (e.missing) return null; throw e } }

/** savant_query: a season's { id -> { worth, surplus, deal3, dealnet, titleodds, addpg } }, empty where the season has none. A file that does not load throws. */
export async function valuesOf(season) {
  const d = await lines(season)
  return new Map(Object.entries((d && d.players) || {}).map(([id, [worth, , surplus, , , deal3, , , dealnet, , , , , , , titleodds, addpg, place, , , homeodds]]) => [id, { worth, surplus, deal3, dealnet, titleodds, addpg: place == null ? null : addpg, homeodds: place == null ? null : homeodds }]))
}
export async function meaningOf(key) {
  const g = (await files.load('meta.json')).money[key]
  return `${g.label}: ${g.what} Use it for: ${g.use} What it can't say: ${g.not}`
}

/** What a player's card adds about his contract's value; null when there is none, or it did not load. */
export async function valueLine(id, season) {
  const d = await lines(season).catch(() => null), q = d && d.players[String(id)]
  if (!q) return null
  const [worth, vorp, surplus, miss, reading, deal, lo, hi, net, left, over, rank, to, ext, thin, title, game, place, low, high] = q
  const structured = {
    ...(game != null ? { points_added_per_game: game, points_added_likely: [low, high], ...(place != null ? { points_added_rank: place } : {}) } : {}),
    ...(worth != null ? { worth, worth_by_vorp: vorp, worth_minus_pay: surplus, usual_miss: miss, reading: READ[reading] } : {}), ...(title != null ? { championship_value: title } : {}), ...(deal != null ? { new_3_year_deal_a_year: deal, new_deal_low: lo, new_deal_high: hi } : {}),
    ...(net != null ? { whole_contract_worth_minus_pay: net, whole_contract_pays: left, whole_contract_worth: over, whole_contract_through: to, whole_contract_rank: rank, ...(ext != null ? { extension_not_started_worth_minus_pay: ext } : {}) } : {}),
    ...(thin ? { low_sample: true } : {}),
    means: 'A model’s estimates. Points added per game is how good he is, over an average player at his position; worth is what this season’s play is worth to a contender under the cap, not what teams usually pay for it; championship value is the points a contender’s title chance would rise with him in an average player’s place; the whole contract is every season left on it, extensions counted, in today’s dollars (a share of each season’s cap); a new deal is the seasons ahead. nba_contract_value has the meanings, the range and any stat per $1M.',
  }
  const gap = reading === 'apart' ? 'the two methods disagree about him' : `${dollars(Math.abs(surplus))} ${surplus > 0 ? 'more' : 'less'} than his pay${reading === 'even' ? ', too close to call' : ''}`
  return { structured, text: `${game != null ? `How good he is, by our model: ${signed(game)} a game over an average player at his position${place != null ? `, ${ordinal(place)} in the league` : ''} (likely ${signed(low)} to ${signed(high)}). ` : ''}${worth != null ? `The model has his ${season} play worth ${dollars(worth)} (${dollars(vorp)} by VORP): ${gap}. ` : ''}${title != null ? `Championship value ${SHOW.titleodds(title)} of title chance for a contender. ` : ''}${net != null && to !== season ? `His whole contract, through ${to}, in today’s dollars: ${dollars(left)} to pay, worth ${dollars(over)}, ${plus(net)} for his team with options counted (for what he is paid, ${ordinal(rank)} in the league)${ext != null ? `; ${plus(ext)} of that is an extension that has not started` : ''}. ` : ''}${deal != null ? `A new 3-year deal: ${dollars(deal)} a year, range ${lo < d.minimum ? `the ${dollars(d.minimum)} minimum` : dollars(lo)} to ${dollars(hi)}. ` : ''}${thin ? 'Low sample: less than half the evidence behind the new deal and the whole contract is his own NBA play. ' : ''}Estimates, not verdicts; nba_contract_value says what each means.` }
}

const any = z.record(z.string(), z.any())
export const tools = [
  {
    name: 'nba_contract_value',
    config: {
      title: 'NBA contract value',
      description:
        'How good an NBA player is (points added per game), his pay, what his play is worth, whether his whole contract is good or bad (every season left, signed extensions counted), what a new 1 to 5-year deal would be worth, any counting stat per $1M. A player gives his numbers; only a stat, a leaderboard; neither, what every number means. Follow read_this for use and limits. Estimates: say "the model has him at" with the range, never overpaid or underpaid as fact.',
      inputSchema: {
        player: z.string().trim().max(80).optional().describe('Name or id.'),
        stat: z.string().trim().max(200).optional().describe('worthfull (worth over 82 games: use first), yearnet, dealnet (worth minus pay, this season or whole), yearedge, dealedge (best and worst contracts), addpg (how good, per game), extnet (unstarted extension), worth, surplus (missed games counted), titleodds (championship value), homeodds (own team\'s title chance), deal1 to deal5 (new deal, a year), salary; or a stat per $1M, e.g. "pts". With a player, several by commas.'),
        season: z.string().trim().max(12).optional().describe('e.g. "2025-26". Worth from 2005-06.'),
        position: z.string().trim().max(10).optional().describe('Guard, Wing, Forward or Center.'),
        team: z.string().trim().max(40).optional().describe('e.g. "BOS".'),
        order: z.enum(['high', 'low']).optional().describe('Default high.'),
        top: z.number().int().min(1).max(50).optional().describe('Default 15.'),
      },
      outputSchema: { season: z.string(), ...Object.fromEntries(['player', 'stat', 'label', 'whole_contract', 'new_deal', 'pools', 'seasons', 'how_it_tested', 'order', 'total', 'numbers', 'stats', 'players', 'money', 'per_1m', 'what_moves_a_new_deal'].map((k) => [k, z.any().optional()])), read_this: z.array(z.string()), notes: z.array(z.string()), url: z.string(), data_as_of: z.string(), source: z.string() },
      annotations: { title: 'NBA contract value', ...READ_ONLY },
    },
    run: (args) => contractValue(args),
  },
]
