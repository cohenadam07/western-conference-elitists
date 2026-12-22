// api/_contract.js — the Contract tab for the connector (Contract tab, Module 5).
//
// Reads the files the card's Contract tab reads: /contracts/p/<nba id>.json (one player: this season's contract, year
// by year, his team's apron line and what it means for him, extension eligibility, every season's salary) and
// /contracts/s/<season>.json (every player's salary that season, for savant_query). Built by
// pipeline/basketball/contracts/build_tab.py from verified salaries and the CBA rules engine. Every salary carries
// its verification tag; every rule sentence names its CBA section. A player with no file has no salary on record.

import { makeLoader } from './_core.js'

const files = makeLoader('contracts', {
  what: 'the Contract tab',
  maxCached: 48,
  shape: (b) => b && typeof b === 'object' && ('history' in b || 'players' in b),
})

// null means there is no file. A file that did not load is not "no salary on record" (B254): the contract says so in a
// note, and salariesOf throws, for savant_query to refuse a question about salaries.
const NOT_LOADED = { note: 'His contract and salaries could not be loaded right now, so they are left out. That does not mean he has none on record; try again in a minute.' }

export async function contractOf(id) {
  try { return await files.load(`p/${encodeURIComponent(String(id))}.json`) } catch (e) { return e.missing ? null : NOT_LOADED }
}

export async function salariesOf(season) {
  try { return await files.load(`s/${season}.json`) } catch (e) { if (e.missing) return null; throw e }
}

export const TAG_WORDS = {
  cba: 'set by the CBA', rule_confirmed: 'one source, equal to a CBA amount', two_source: 'two independent sources agree',
  rule_supported: 'no two sources agree; the CBA rules support this figure', hand_checked: 'checked by hand',
  auto_switched: "ESPN's figure predates his move; Basketball-Reference's fits it", reported: 'one source',
  disputed: 'the sources disagree (both figures kept)', not_available: 'not available',
}

const money = (v) => (v == null ? null : '$' + Math.round(v).toLocaleString('en-US'))
const pct = (v) => (v == null ? null : +(100 * v).toFixed(2))
const cites = (rules) => (rules || []).map((r) => `${r.cba} CBA ${r.section}${r.page ? `, p.${r.page}` : ''}`)
const tagOf = (r) => (r.tag === 'disputed' && r.marker === 'flag' ? 'disputed (far apart)' : r.tag)

// A payroll with a figure still to come, against the four lines: which it is over whatever the figure is, and which are open.
// `settled: false` says there is no line to quote. at_least_line is the field this replaced (Nov 30, 2026): kept for anyone
// reading it, and null where what is on file is over no line, which read as "under the cap" when the cap is the open question.
const LINES = ['salary cap', 'tax', 'first apron', 'second apron']
const OVER = { 'under the cap': 0, 'over the cap': 1, taxpayer: 2, 'first apron': 3, 'second apron': 4 }
function floorOf(l) {
  const n = OVER[l.at_least_line] ?? 0
  return { settled: false, at_least: l.at_least, over_for_certain: LINES.slice(0, n), not_settled: LINES.slice(n), at_least_line: n ? l.at_least_line : null }
}

/** The contract for the connector: { structured, lines }, and a note when it did not load. `history` adds every season's salary. */
export function contractBlock(d, { history = false, season = null } = {}) {
  if (!d) return { structured: null, lines: [] }
  if (d === NOT_LOADED) return { structured: null, lines: [], note: d.note }
  const c = d.current
  const s = {
    season: d.season,
    as_of: d.as_of,
    current: c ? {
      team: c.team, team_name: c.team_name, type: c.type, salary: c.salary, share_of_cap_pct: pct(c.share_of_cap),
      rank_league: c.rank_league, rank_position: c.rank_position, years_left: c.years_left, dollars_left: c.dollars_left,
      two_way_pay: c.two_way_pay ?? null, free_agent: c.free_agent ? { summer: c.free_agent.summer, type: c.free_agent.type, earlier: c.free_agent.earlier || null } : null,
      tag: (d.years[0] || {}).tag || null, figure_basis: (d.years[0] || {}).figure_basis || null,
    } : null,
    years: d.years.map((y) => ({ season: y.season, salary: y.salary, share_of_cap_pct: pct(y.share_of_cap), cap_set: y.cap_set, option: y.option,
      option_status: y.option_status, option_deadline: y.option_deadline ? y.option_deadline.date : null, guarantee: y.guarantee,
      dead_money: y.dead_money, two_way: y.two_way, tag: tagOf(y),
      share_projected: y.share_projected ? { cap: y.share_projected.cap, share_pct: pct(y.share_projected.share), ceiling: y.share_projected.ceiling,
        share_at_ceiling_pct: pct(y.share_projected.share_at_ceiling), reported: y.share_projected.reported, source: y.share_projected.source,
        note: 'projected: a reported league projection, not a set cap; the ceiling is the CBA 10%-a-year limit' } : null, sources: (y.sources || []).map((x) => ({ source: x.source, value: x.value, url: x.url })) })),
    team_line: d.team_line ? { team: d.team_line.team, team_salary: d.team_line.team_salary, line: d.team_line.line,
      ...(d.team_line.incomplete ? { ...floorOf(d.team_line), incomplete: true, missing: d.team_line.missing,
        note: 'A salary is still to come, so nothing here is the payroll: at_least is the floor (say "at least"). The team is over the lines in over_for_certain; whether it is over those in not_settled is not known yet, so do not say it is under them. at_least_line is deprecated.' } : { settled: true }),
      hard_cap: d.team_line.hard_cap ? { line: d.team_line.hard_cap.line, amount: d.team_line.hard_cap.amount, trigger: d.team_line.hard_cap.trigger } : null } : null,
    apron: d.apron.map((a) => ({ text: a.text, rules: cites(a.rules) })),
    extension: d.extension ? { status: d.extension.status, reason: d.extension.reason || null, window: d.extension.window || null,
      max_seasons_from_signing: d.extension.max_seasons_from_signing ?? null, first_year_max: d.extension.first_year_max ?? null, first_year: d.extension.first_year ?? null,
      higher_max: d.extension.higher_max ? d.extension.higher_max.meets : null, rules: cites(d.extension.rules) } : null,
    free_agency: d.free_agency ? { summer: d.free_agency.summer, type: d.free_agency.type, team_rights: d.free_agency.team_rights ? d.free_agency.team_rights.rights : null } : null,
    tags: TAG_WORDS,
    yos_check: c && c.yos_check ? c.yos_check : null,
    note: 'Years of service are counted from seasons he played or was under contract on a roster (waived pay and two-way contracts without games don\'t count), checked against his minimum salary where he is on one (yos_check). Nothing is estimated in a salary: one not on file is null.',
  }
  const rows = (d.history || []).filter((r) => history || !season || r.season === season)
  if (history || season) {
    s.salary_history = rows.map((r) => ({ season: r.season, team: r.team_code || r.team, team_name: r.team_name, salary: r.salary,
      share_of_cap_pct: pct(r.share_of_cap), tag: tagOf(r), dead_money: !!r.dead_money, note: r.reason || r.partial || null }))
    s.first_verified_season = d.first_verified_season
  }
  const L = []
  if (c) {
    const fa = c.free_agent || {}
    L.push(c.type === 'two-way'
      ? `Contract (${d.season}): two-way with ${c.team_name || c.team}${c.two_way_pay ? `, ${money(c.two_way_pay)} two-way pay` : ''}; two-way pay does not count in Team Salary.`
      : `Contract (${d.season}): ${c.salary != null ? `${money(c.salary)}, ${pct(c.share_of_cap)}% of the salary cap` : 'salary not available'}, ${c.team_name || c.team} (${TAG_WORDS[(d.years[0] || {}).tag] || 'verification not stated'})`
        + `${c.rank_league ? `; ${c.rank_league[0]} of ${c.rank_league[1]} salaries` : ''}. ${c.years_left == null ? 'Seasons and money left: not available.' : `${c.years_left} season${c.years_left === 1 ? '' : 's'}${c.dollars_left != null ? `, ${money(c.dollars_left)}` : ''} left, options included.`}`
        + `${fa.summer ? ` Free agent ${fa.summer} (${fa.type})${fa.earlier ? `, or ${fa.earlier.summer} if ${fa.earlier.if}` : ''}.` : ''}`)
    const later = d.years.filter((y) => y.season > d.season)
    if (later.length) L.push(`Later seasons: ${later.map((y) => `${y.season} ${money(y.salary)}${y.option ? ` (${y.option} option${y.option_status && y.option_status.startsWith('exercised') ? ', exercised' : ''})` : ''}`).join('; ')}.`)
    if (d.team_line && d.team_line.incomplete) L.push(`${d.team_line.team_name || d.team_line.team}: at least ${money(d.team_line.at_least)} Team Salary, ${d.team_line.at_least_line === 'under the cap' ? 'cap position not settled yet' : `at least ${d.team_line.at_least_line}`}; waiting on ${d.team_line.missing.map((m) => `${m.player} (${m.short})`).join('; ')}.${d.team_line.hard_cap ? ` Reported hard-capped at the ${d.team_line.hard_cap.line}.` : ''}`)
    else if (d.team_line) L.push(`${d.team_line.team_name || d.team_line.team}: ${money(d.team_line.team_salary)} Team Salary, ${d.team_line.line}${d.team_line.hard_cap ? `; hard-capped at the ${d.team_line.hard_cap.line}` : ''}.`)
    for (const a of d.apron) L.push(`${a.text}${cites(a.rules).length ? ` [${cites(a.rules).join('; ')}]` : ''}`)
    if (d.extension) L.push(`Extension: ${d.extension.status}${d.extension.reason ? ` (${d.extension.reason})` : ''}${d.extension.window && d.extension.window.closes ? `; window ${d.extension.window.opens} to ${d.extension.window.closes}${d.extension.window.offseason_only_before ? `, off-season only before ${d.extension.window.offseason_only_before}` : ''}` : ''}${d.extension.first_year_max ? `; first year up to ${money(d.extension.first_year_max)}` : ''}.${d.extension.first_year ? ` ${d.extension.first_year.text}.` : ''}`)
    const proj = d.years.filter((y) => y.share_projected)
    if (proj.length) L.push(`Projected share of the cap: ${proj.map((y) => `${y.season} ${pct(y.share_projected.share)}% of a projected ${money(y.share_projected.cap)} (${pct(y.share_projected.share_at_ceiling)}% at the 10% ceiling, ${money(y.share_projected.ceiling)}; reported ${y.share_projected.reported})`).join('; ')}.`)
  } else {
    L.push(`No NBA contract on file for ${d.season}.`)
  }
  if (s.salary_history && s.salary_history.length) {
    L.push(`Salary${history ? ` by season (verified from ${d.first_verified_season || '—'})` : ` in ${season}`}: ${s.salary_history.map((r) => `${r.season} ${r.team} ${money(r.salary) || 'not available'} [${r.tag}]${r.dead_money ? ' dead money' : ''}`).join('; ')}.`)
  }
  return { structured: s, lines: L }
}
