// wce_check_numbers (connector 3.13.0, Dec 2026): checks the numbers in an answer against the data.
//
// An assistant writes an answer from WCE tool results, then hands this tool each number it is about to
// state: the tool and arguments it came from, the stat, and the value (and percentile and pool) as the
// answer writes them. Each source tool is run again, here, through the same code the assistant called,
// and every number is compared with what that code returns now. Nothing is computed a second way: the
// point is that a number in the answer is a number in the data, for the same player, season, stat and
// pool, rounded no further than the answer shows. Derived numbers (a difference, a rank inside a group
// the assistant made) are checked through a tool that returns them, such as savant_query or savant_sql.
//
// Rules held by tools/savant-mcp/checknumbers.mjs and tools/bug-squash/b215_connector.mjs:
//   - a value passes only if the data, rounded to the places the answer shows, equals it;
//   - a percentile passes only in the pool the answer names (its position is read before "all" or "league"); one right in another pool
//     fails and says which pool it belongs to; a percentile with no pool passes only with a note;
//   - a stat that is not tracked, or not in the result, is "not found", never a pass;
//   - the source tool runs with its own argument checks, once per distinct call, at most MAX_RUNS.
import { z } from 'zod'
import { READ_ONLY, SavantError, norm } from './_core.js'

const MAX_CHECKS = 25
const MAX_RUNS = 6
const NEVER_RERUN = new Set(['wce_check_numbers', 'savant_analyze'])

// "36.8%", ".574", "+1.2", "−0.1", "$12,400,000", "$15.2M", "31" -> { n, places, percent, scale }
const SCALE = { k: 1e3, m: 1e6, b: 1e9 }
export function parseClaim(v) {
  if (typeof v === 'number') {
    const s = String(v)
    return Number.isFinite(v) ? { n: v, places: s.includes('.') ? s.split('.')[1].length : 0, percent: false } : null
  }
  const s = String(v ?? '').trim().replace(/[−–]/g, '-').replace(/[$,\s]/g, '').replace(/^\+/, '')
  const big = s.match(/^(-?[\d.]+)(k|m|b|million|billion)$/i)       // "$15.2M": 15.2, in millions
  if (big) { const c = parseClaim(big[1]); return c && { ...c, scale: SCALE[big[2][0].toLowerCase()] } }
  const m = s.match(/^(-?)(\d*)(?:\.(\d+))?(%?)(st|nd|rd|th)?$/i)
  if (!m || (!m[2] && !m[3])) return null
  return { n: Number(`${m[1]}${m[2] || '0'}${m[3] ? '.' + m[3] : ''}`), places: m[3] ? m[3].length : 0, percent: m[4] === '%' }
}

// A figure given only as a limit: "<1%", ">99%", "90%+" (cbb_season_ahead: its tests can't tell those apart). It matches the same limit and nothing
// else: "0.4%" is not "<1%", because the data never said 0.4.
const limitOf = (v) => {
  const t = String(v ?? '').toLowerCase().replace(/\b(under|less than|below)\s+/, '<').replace(/\b(over|more than|above)\s+/, '>').replace(/\s/g, '')
  return /^[<>]\d+(\.\d+)?%$|^\d+(\.\d+)?%\+$/.test(t) ? t : null
}

const roundTo = (x, places) => Math.round(x * 10 ** places + (x >= 0 ? 1e-9 : -1e-9)) / 10 ** places
const same = (claim, actual) => Number.isFinite(actual) && roundTo(actual / (claim.scale || 1), claim.places) === roundTo(claim.n, claim.places)

// A value matches as written, or as a share written as a percent (.574 true shooting as "57.4%"). B216 (Dec 2026): a
// percent is compared in percent units. "0.7%" passed for .663, because .663 rounds to 0.7 before the sign is read.
const SHARE = /^[-+]?0?\.\d{3,}$|^[-+]?1\.0{3,}$/
function valueMatch(claim, rec) {
  if (claim.limit) return limitOf(rec.display ?? rec.shown ?? rec.value) === claim.limit ? 'exact' : null
  const text = String(rec.display ?? rec.shown ?? '').trim().replace(/[−–]/g, '-')
  const shown = parseClaim(text), v = typeof rec.value === 'number' ? rec.value : null
  const share = shown ? !shown.percent && SHARE.test(text) : v != null && Math.abs(v) <= 1
  if (claim.percent) {
    if (shown && shown.percent) {
      // the value behind "57.4%" can be kept as 57.42 or as .5742
      const fine = v == null ? null : [v, v * 100].find((x) => Math.abs(x - shown.n) <= 0.5 * 10 ** -shown.places + 1e-6)
      return [shown.n, fine].some((x) => same(claim, x)) ? 'exact' : null
    }
    if (share) {
      if ([v, shown && shown.n].some((x) => typeof x === 'number' && same(claim, x * 100))) return 'as a percent'
      return !shown && claim.places === 1 && v === claim.n ? 'unmarked' : null      // 0.7 in a field with no sign may be 0.7%
    }
  }
  if (share && claim.places === 0 && claim.n !== v) return null                     // "1" is not .663, however it rounds
  return [v, shown && shown.n * (shown.scale || 1)].some((x) => same(claim, x)) ? 'exact' : null
}

// ---- the pools ---------------------------------------------------------------------------------
// The pools a record carries, as { key, label, v }: league_percentile -> league, position_percentile -> position,
// savant_query's pct_position -> position, percentile -> the pool the row or the result names, else its basis ("cohort").
// CBB and CFB name theirs in pool.name and give the percentile before the opponent adjustment beside it (B216).
const poolText = (p) => (typeof p === 'string' ? p : p && typeof p === 'object' ? p.name === 'position' || p.name === 'all' ? null : p.name || p.short_label || p.label || null : null)
const RAW = 'before adjustment'
function poolsOf(h, root, args = {}) {
  const { rec, path } = h
  const out = []
  const put = (key, v, label) => { if (typeof v === 'number') out.push({ key: norm(key), label: label || key, v }) }
  const position = [rec, ...[...path].reverse()].map((o) => o.position).find((x) => typeof x === 'string') || (root.player && root.player.position) || null
  const named = root.pools && root.pools.position_label
  const label = (k) => (k === 'position' ? named || position || 'position'
    : k === 'similar pay' && typeof (root.pools || {}).similar_pay === 'string' ? `similar pay, ${root.pools.similar_pay}`      // nba_contract_value
    : k === 'pool' ? (root.pools && root.pools.selected && root.pools.selected.label) || 'pool'
      : root.pools && root.pools[k] && root.pools[k].label ? root.pools[k].label
        : /^(season|all time)$/.test(k) && (named || position) ? `${named || position}, ${k}` : k)
  if (h.kind === 'field') {
    // a field with its percentiles beside it: bpm, bpm_position_percentile
    for (const [k, v] of Object.entries(h.holder)) {
      const m = k.startsWith(`${h.field}_`) && k.endsWith('_percentile') && k.slice(h.field.length + 1, -'_percentile'.length)
      if (m) put(m, v, label(norm(m)))
    }
    return out
  }
  for (const [k, v] of Object.entries(rec)) {
    if (k === 'percentile') {
      let text = poolText(rec.pool) || (root.basis ? null : poolText(root.pool))
      let key = text || root.basis || 'shown'
      if (!text && root.basis === 'cohort') {
        // the filters made the cohort: a position alone is that position, and no filter at all is the league
        const cut = ['team', 'age_min', 'age_max', 'exp_min', 'exp_max', 'min_mpg'].some((x) => args[x] != null) || args.qualified_only === false
        const at = root.position && root.position !== 'All' ? root.position : null
        text = cut ? 'cohort' : at ? `${at}s` : 'league'
        key = 'cohort'
      } else if (!text && !root.basis && typeof root.position === 'string' && !/^all$/i.test(root.position)) text = `${root.position}s`      // nfl_leaderboard
      put(key, v, text || key)
    } else if (k.endsWith('_percentile')) put(k.slice(0, -'_percentile'.length), v, label(norm(k.slice(0, -'_percentile'.length))))
    else if (k.startsWith('pct_')) put(k.slice(4), v, label(norm(k.slice(4))))
  }
  const main = out.find((x) => 'percentile' in rec && x.v === rec.percentile)
  if (main && typeof rec.before_adjustment === 'number') out.push({ key: RAW, label: `${main.label}, raw`, v: rec.before_adjustment })
  return out
}

// What a pool's words say: whose position, or the whole league; and what else narrows it.
const POSITIONS = [['guard', /\bguards?\b/], ['wing', /\bwings?\b/], ['forward', /\bforwards?\b/], ['center', /\bcent(er|re)s?\b/], ['big', /\bbigs?\b/],
  ['qb', /\b(qbs?|quarterbacks?)\b/], ['rb', /\b(rbs?|running backs?)\b/], ['wr', /\b(wrs?|wide receivers?|receivers?)\b/], ['te', /\b(tes?|tight ends?)\b/],
  ['ol', /\b(ol|ot|og|oc|offensive (line(men|man)?|tackles?|guards?|centers?))\b/], ['cb', /\b(cbs?|cornerbacks?|corners?)\b/], ['s', /\b(safety|safeties)\b/], ['lb', /\b(lbs?|linebackers?)\b/],
  ['ed', /\b(ed|edge( rushers?| defenders?)?)\b/], ['di', /\b(di|dts?|dl|interior|defensive (line(men|man)?|tackles?))\b/], ['k', /\bkickers?\b/], ['p', /\bpunters?\b/]]
const CONFERENCE = /\b(acc|sec|a 10|big (?:east|sky|south|ten|12|west)|caa|cusa|ivy|maac|mac|meac|mvc|nec|ovc|pac 12|patriot|socon|southland|swac|sun belt|wcc|wac|mountain west|horizon|asun|summit|america east|american|conference)\b/
function wordsOf(text) {
  let t = ` ${norm(text)} `
  const conf = (t.match(CONFERENCE) || [])[1] || null
  if (conf) t = t.replace(CONFERENCE, ' ')                    // "Big Ten" is not bigs
  const allTime = /\ball time\b|\bever\b|\bin history\b|\bevery season\b/.test(t)
  t = t.replace(/\ball time\b|\bevery season\b/g, ' ')
  const positions = POSITIONS.filter(([, re]) => re.test(t)).map(([k]) => k)
  const age = /\bage\b|\byears? olds?\b/.test(t) ? (t.match(/\b(\d\d) years? olds?\b/) || [])[1] || 'his' : null
  return {
    positions, any: !positions.length && /\bpositions?\b|\bpeers\b/.test(t) && !/\ball positions\b/.test(t),
    league: /\b(league|nba|nfl|fbs|d1|division i|ncaa|all|every|everyone|everybody|whole|entire|overall|qualified)\b/.test(t),
    allTime, age, conf, high: /\bhigh major\b/.test(t), raw: /\braw\b|\bunadjusted\b|\bbefore (the )?(opponent )?adjustment\b/.test(t), adjusted: /\badjusted\b/.test(t) && !/\bunadjusted\b/.test(t),
    seasons: [...t.matchAll(/\b(\d{4}) (\d\d)\b(?! on\b)/g)].map((m) => `${m[1]}-${m[2]}`),
  }
}
const FILLER = new Set('vs versus against among amongst like the a an of in at to for his her their this that these all every other player players qualified pool percentile compared with wide season'.split(' '))

// "vs guards", "league-wide", "among all centers", "position" -> the pool it names. null: none named; undefined: not one
// of these. The position is read before the league ("among all centers" is the centers), and what narrows a pool (his
// age, a conference, all-time) has to be said by the answer too.
function poolNamed(asked, pools, root) {
  if (!asked) return null
  const a = norm(asked), A = wordsOf(asked)
  const exact = pools.find((p) => p.key === a || norm(p.label) === a)
  if (exact) return exact
  const isPos = A.any || A.positions.length > 0
  const fits = pools.filter((p) => {
    const P = wordsOf(`${p.label} ${p.key === 'all time' ? 'all time' : ''}`)
    if (p.key === RAW ? !A.raw : A.raw !== P.raw && (A.raw || A.adjusted)) return false
    if (!!A.age !== !!P.age || (A.age > '' && A.age !== 'his' && P.age !== 'his' && A.age !== P.age)) return false
    if (!!A.conf !== !!P.conf || (A.conf && ![A.conf, P.conf].includes('conference') && A.conf !== P.conf)) return false
    if (A.high !== P.high || A.allTime !== P.allTime) return false
    const seasons = P.seasons.length ? P.seasons : /^\d{4}-\d\d$/.test(root.season || '') ? [root.season] : []
    if (!A.allTime && !P.age && A.seasons.length && seasons.length && !A.seasons.some((x) => seasons.includes(x))) return false
    const pIsPos = p.key === 'position' || P.any || P.positions.length > 0
    if (isPos) return pIsPos && (A.any || !P.positions.length ? A.any : A.positions.some((x) => P.positions.includes(x)))
    if (A.league) return !pIsPos && P.league
    const left = a.split(' ').filter((w) => !FILLER.has(w)), has = new Set([...norm(p.label).split(' '), ...p.key.split(' ')])
    return left.length ? left.every((w) => has.has(w)) || p.key.split(' ').every((w) => a.split(' ').includes(w)) : p.key === 'season' && /\bseason\b/.test(a)
  })
  return fits[0]
}

// ---- finding the stat, and whose it is ---------------------------------------------------------
// Every object in a result, with the objects around it (a leaderboard row sits in a list; a player's stat sits under
// the player).
function* walk(x, path = [], list = null) {
  if (Array.isArray(x)) { for (const v of x) yield* walk(v, path, x); return }
  if (!x || typeof x !== 'object') return
  yield { rec: x, path, list }
  for (const v of Object.values(x)) if (v && typeof v === 'object') yield* walk(v, [...path, x], list)
}

const text = (v) => typeof v === 'string' || typeof v === 'number'
const pickNames = (o, keys) => keys.map((k) => o[k]).filter(text).map((v) => norm(String(v))).filter(Boolean)
// The names that make a record somebody's (a row, a comp, a five-man unit), and the ones that only describe him (his team).
const unitOf = (o) => ['names', 'players'].map((k) => o[k]).find((v) => Array.isArray(v) && v.length && v.every((x) => typeof x === 'string')) || null
const NAMED = ['name', 'player', 'fighter'], ABOUT = ['team', 'coach', 'school', 'abbr']
const isNamed = (o) => NAMED.some((k) => typeof o[k] === 'string') || !!unitOf(o)
const nameOf = (o) => (unitOf(o) ? unitOf(o).join(' / ') : String(NAMED.map((k) => o[k]).find((v) => typeof v === 'string') || ABOUT.map((k) => o[k]).find(text) || ''))
const SUBJECT = ['player', 'team', 'fighter', 'coach', 'prospect', 'gm']
const ROW = ['season', 'group', 'split', 'type', 'month', 'fn', 'date']
const rowOf = (chain) => [...chain].reverse().flatMap((o) => ROW.map((k) => o[k]).filter(text)).join(' ') || null

// 2 for the name itself, 1 for part of it, 0 for neither. "D. Bane" in a unit answers to "Desmond Bane".
const nameFits = (names, w) => (names.includes(w) ? 2 : w.length > 3 && names.some((v) => v.includes(w)) ? 1 : 0)
function unitFits(unit, who) {
  const men = unit.map((x) => norm(x).split(' '))
  const parts = String(who).split(/\s*(?:\/|,|&|\+|\band\b)\s*/i).map((x) => norm(x).split(' ')).filter((x) => x[0])
  const is = (m, q) => m.slice(1).join(' ') === q.slice(1).join(' ') ? m[0][0] === q[0][0] : q.length === 1 && m.slice(1).includes(q[0])
  return parts.length && parts.every((q) => men.some((m) => is(m, q))) ? (parts.length === men.length ? 2 : 1) : 0
}

// The records in a result that hold `stat` (for `who`, when the result lists many), each with the record it belongs to.
export function findStat(root, stat, who) {
  const s = norm(stat)
  const w = who ? norm(who) : null
  // a board says its one stat at the top: { key, label }, or a key and a label side by side
  const rootStat = root.stat && typeof root.stat === 'object' ? [root.stat.key, root.stat.label] : typeof root.stat === 'string' ? [root.stat, root.label] : []
  const onBoard = rootStat.filter((x) => typeof x === 'string').map(norm).includes(s)
  // and a table names its columns: "Net rating" is net
  const column = Array.isArray(root.columns) ? root.columns.find((c) => c && typeof c === 'object' && c.label && norm(c.label) === s) : null
  const is = (k) => norm(k) === s || (column && k === column.key)
  const subjects = SUBJECT.map((k) => root[k]).filter((x) => x && (typeof x === 'object' ? !Array.isArray(x) : typeof x === 'string'))
  const subjectNames = subjects.flatMap((x) => (typeof x === 'string' ? [norm(x)] : pickNames(x, [...NAMED, ...ABOUT, 'id'])))
  const hits = []
  for (const { rec, path, list } of walk(root)) {
    if ([rec.key, rec.label, rec.stat].some((k) => typeof k === 'string' && norm(k) === s) && 'value' in rec && rec !== root) { hits.push({ rec, path, list, kind: 'stat' }); continue }
    if (onBoard && 'value' in rec && rec !== root.stat && rec !== root && isNamed(rec)) { hits.push({ rec, path, list, kind: 'stat' }); continue }
    // a career series: { key, label, seasons: [{ season, value }] }
    const over = path[path.length - 1]
    if (over && over !== root && !('value' in over) && 'value' in rec && [over.key, over.label].some((k) => typeof k === 'string' && norm(k) === s)) { hits.push({ rec, path, list, kind: 'stat' }); continue }
    const k = Object.keys(rec).find((k) => is(k) && (text(rec[k]) || (rec[k] && typeof rec[k] === 'object' && 'value' in rec[k])))
    if (!k || (rec === root && rootStat.includes(rec[k]))) continue
    // savant_query and the CBB career: stats.ts = { value, pct_position }
    if (typeof rec[k] === 'object') hits.push({ rec: rec[k], path: [...path, rec], list, kind: 'stat' })
    else hits.push({ rec: { value: rec[k], display: typeof rec[k] === 'string' ? rec[k] : undefined }, path: [...path, rec], list, kind: 'field', holder: rec, field: k })
  }
  const out = []
  for (const h of hits) {
    const chain = [h.rec, ...[...h.path].reverse()].filter((o) => o !== root)
    const owner = chain.find(isNamed) || null
    const own = !owner || subjects.includes(owner)             // the result's own subject, not a comp or a teammate
    const about = own ? null : owner
    const hit = { ...h, owner: about, row: rowOf(chain), subject: own && subjects.length > 0 }
    if (!w) { out.push(hit); continue }
    const soft = chain.flatMap((o) => pickNames(o, ABOUT)), row = chain.flatMap((o) => pickNames(o, ROW))
    hit.fit = about ? Math.max(nameFits(pickNames(about, [...NAMED, 'id']), w), unitOf(about) ? unitFits(unitOf(about), who) : 0)
      : Math.max(nameFits(subjectNames, w), nameFits(soft, w), row.includes(w) || norm(hit.row) === w ? 2 : 0)
    if (hit.fit) out.push(hit)
  }
  const best = w ? out.filter((h) => h.fit === Math.max(...out.map((x) => x.fit))) : out
  // A stat's own record (with its percentiles) before a bare field of the same name.
  return [...best.filter((h) => h.kind === 'stat'), ...best.filter((h) => h.kind !== 'stat')]
}

// One record against the claim: its verdict, and the words for it.
function weigh(check, claim, h, root) {
  const { rec } = h
  const pools = poolsOf(h, root, check.args || {})
  const actual = { value: rec.value ?? null, display: rec.display ?? rec.shown ?? null, percentiles: Object.fromEntries(pools.map((p) => [p.key, p.v])) }
  if (rec.low_sample) actual.low_sample = true
  const notes = []
  let ok = true
  const how = claim ? valueMatch(claim, rec) : null
  if (claim) {
    if (!how) { ok = false; notes.push(`The data says ${actual.display ?? rec.value}, not ${check.value}.`) }
    else if (how === 'as a percent') notes.push(`Same number, written as a percent (the data shows ${actual.display ?? rec.value}).`)
    else if (how === 'unmarked') notes.push(`The data shows ${rec.value} with no percent sign: make sure it is a percent, not a share.`)
  }
  if (check.percentile != null) {
    const p = parseClaim(check.percentile)
    if (!p || !pools.length) { ok = false; notes.push(pools.length ? `"${check.percentile}" is not a percentile.` : 'This result has no percentile for that stat.') }
    else {
      const named = poolNamed(check.pool, pools, root)
      const matching = pools.filter((x) => Math.round(x.v) === Math.round(p.n))
      if (named) {
        if (Math.round(named.v) !== Math.round(p.n)) {
          ok = false
          notes.push(matching.length ? `${p.n} is the ${matching.map((x) => x.key).join(' or ')} percentile; ${named.key} is ${named.v}.` : `The ${named.key} percentile is ${named.v}, not ${p.n}.`)
        }
      } else if (check.pool) {
        ok = false; notes.push(`"${check.pool}" is not one of this result's pools (${pools.map((x) => (norm(x.label) !== x.key ? `${x.key}: ${x.label}` : x.label)).join('; ')}).`)
      } else if (!matching.length) {
        ok = false; notes.push(`No pool has ${p.n}: ${pools.map((x) => `${x.key} ${x.v}`).join(', ')}.`)
      } else notes.push(`Name the pool: ${p.n} is the ${matching.map((x) => x.key).join(' or ')} percentile.`)
    }
  }
  if (rec.low_sample) notes.push('Low sample: the answer must say so.')
  return { ...h, ok, how, actual, notes }
}

function judge(check, root) {
  const out = { stat: check.stat, who: check.who || null, claimed: { value: check.value ?? null, percentile: check.percentile ?? null, pool: check.pool || null } }
  const NOT_TRACKED = { ...out, verdict: 'not tracked', note: 'The data lists this stat as not tracked for this season: say so, never a number.' }
  if (Array.isArray(root.not_tracked) && root.not_tracked.some((t) => norm(typeof t === 'string' ? t : t.key || t.label) === norm(check.stat))) return NOT_TRACKED
  let pool = findStat(root, check.stat, check.who)
  if (!pool.length) return { ...out, verdict: 'not found', note: `No "${check.stat}"${check.who ? ` for ${check.who}` : ''} in what ${check.tool} returns for these arguments. Use the stat's key or label as the result writes it.` }
  // The result's own subject before anyone listed under him (a profile's comps), and his shallowest records. With no
  // subject and no who, one row among many could match a wrong number to someone else's: the answer has to say whose.
  const shallowest = (hs) => { const depth = Math.min(...hs.map((h) => h.path.length)); return hs.filter((h) => h.path.length === depth) }
  const his = pool.filter((h) => h.subject)
  if (his.length) pool = shallowest(his)
  else if (!check.who) pool = shallowest(pool)
  const keyOf = (h) => (h.owner ? `${h.owner.id ?? ''}|${nameOf(h.owner)}` : h.subject ? 'subject' : pickNames([h.rec, ...h.path].find((o) => o !== root && pickNames(o, ABOUT).length) || {}, ABOUT).join('|') || h.row || '')
  // rows of one list with nothing on them to tell one from another
  const blind = pool.filter((h) => h.list && !h.owner && !h.row)
  if (blind.some((h, i) => blind.some((x, k) => k > i && x.list === h.list && x.holder !== h.holder))) return { ...out, verdict: 'not found', note: `Several rows in this result hold "${check.stat}" and nothing on them says which is which: check it through a call that returns the one row.` }
  const owners = new Map(pool.map((h) => [keyOf(h), h]))
  if (owners.size > 1) {
    const names = [...owners.values()].map((h) => (h.owner ? nameOf(h.owner) : h.row)).filter(Boolean)
    return { ...out, verdict: 'not found', note: check.who ? `"${check.who}" fits ${owners.size} rows here (${names.slice(0, 6).join('; ')}${names.length > 6 ? '; ...' : ''}): name one in full.` : `Several rows in this result hold "${check.stat}": say whose with who.` }
  }
  if (pool.every((h) => h.rec.value == null && (h.rec.tracked === false || /not tracked/i.test(h.rec.display || '')))) return NOT_TRACKED
  const limit = limitOf(check.value), claim = check.value == null ? null : limit ? { limit } : parseClaim(check.value)
  if (check.value != null && !claim) return { ...out, verdict: 'not found', note: `"${check.value}" is not a number this tool can read.` }
  // A stat can sit in more than one of his records (a season each, a card and its contract). The value and the percentile
  // have to come from the same one; where rows differ, the one that matched is named, never passed in silence.
  const scored = pool.map((h) => weigh(check, claim, h, root))
  const pick = scored.find((h) => h.ok) || scored.find((h) => h.how && Object.keys(h.actual.percentiles).length) || scored.find((h) => h.how) || scored.find((h) => Object.keys(h.actual.percentiles).length) || scored[0]
  const rows = [...new Set(scored.map((h) => h.row).filter(Boolean))]
  if (rows.length > 1) pick.notes.push(pick.ok ? `That is the ${pick.row} row, one of ${rows.length} here: make sure the answer says so.` : `Compared with ${rows.length} rows (${rows.slice(0, 4).join(', ')}${rows.length > 4 ? ', ...' : ''}); the closest is ${pick.row}.`)
  return { ...out, verdict: pick.ok ? 'pass' : 'wrong', actual: pick.actual, ...(pick.notes.length ? { note: pick.notes.join(' ') } : {}) }
}

export function checkTool(available) {
  const byName = new Map(available.filter((t) => !NEVER_RERUN.has(t.name)).map((t) => [t.name, t]))
  return {
    name: 'wce_check_numbers',
    config: {
      title: 'Check an answer\'s numbers against WCE data',
      description:
        'Checks the numbers in an answer against WCE data before it is sent. For each number: the tool and args it came from, the stat (key or label as the result writes it), who (for a list), and the value, percentile and pool as the answer writes them. Re-runs each source and returns pass or wrong per number (the value at the answer\'s rounding, the percentile in the named pool), with the right figure.',
      inputSchema: {
        checks: z.array(z.object({
          tool: z.string().max(40).describe('The WCE tool the number came from.'),
          args: z.record(z.string(), z.any()).optional().describe('Its arguments, as called.'),
          stat: z.string().max(80).describe('Stat key or label, or a field such as points.'),
          who: z.string().max(80).optional().describe('Player or team, when the result is a list.'),
          value: z.union([z.number(), z.string().max(24)]).optional().describe('As written, e.g. "36.8%".'),
          percentile: z.union([z.number(), z.string().max(8)]).optional(),
          pool: z.string().max(60).optional().describe('As written, e.g. "among guards".'),
        })).min(1).max(MAX_CHECKS).describe(`Up to ${MAX_CHECKS} numbers, from up to ${MAX_RUNS} different calls.`),
      },
      outputSchema: {
        all_pass: z.boolean(),
        passed: z.number().int(),
        failed: z.number().int(),
        checks: z.array(z.object({
          n: z.number().int(),
          tool: z.string(),
          stat: z.string(),
          who: z.string().nullable().optional(),
          claimed: z.object({ value: z.any(), percentile: z.any(), pool: z.string().nullable() }).optional(),
          verdict: z.enum(['pass', 'wrong', 'not found', 'not tracked', 'not checked']),
          actual: z.object({ value: z.any(), display: z.any(), percentiles: z.record(z.string(), z.number()), low_sample: z.boolean().optional() }).optional(),
          note: z.string().optional(),
        })),
        data_as_of: z.union([z.string(), z.array(z.string()), z.null()]),
        notes: z.array(z.string()),
        source: z.string(),
      },
      annotations: { title: 'Check an answer\'s numbers against WCE data', ...READ_ONLY },
    },
    run: async ({ checks }) => {
      const runs = new Map()
      for (const c of checks) {
        const t = byName.get(c.tool)
        if (!t) throw new SavantError(`"${c.tool}" is not a tool this tool can check from${NEVER_RERUN.has(c.tool) ? '' : ' on this connection'}. Check numbers from the tool that gave them.`)
        const id = `${c.tool} ${JSON.stringify(c.args || {})}`
        if (!runs.has(id)) runs.set(id, { tool: t, args: c.args || {} })
      }
      if (runs.size > MAX_RUNS) throw new SavantError(`These checks need ${runs.size} different source calls; at most ${MAX_RUNS} a call. Split them.`)
      const results = new Map()
      await Promise.all([...runs].map(async ([id, { tool, args }]) => {
        const parsed = z.object(tool.config.inputSchema || {}).safeParse(args)
        if (!parsed.success) { results.set(id, { error: `The args are not valid for ${tool.name}: ${parsed.error.issues.map((i) => `${i.path.join('.') || 'args'} ${i.message}`).join('; ')}` }); return }
        try {
          const r = await tool.run(parsed.data)
          let root = r.structured
          if (!root) { try { root = JSON.parse(r.text) } catch { root = null } }
          results.set(id, root ? { root } : { error: `${tool.name} returned text only; its numbers can't be checked here.` })
        } catch (err) {
          results.set(id, { error: err instanceof SavantError ? err.message : `${tool.name} failed when run again.` })
        }
      }))
      const out = checks.map((c, i) => {
        const r = results.get(`${c.tool} ${JSON.stringify(c.args || {})}`)
        const base = { n: i + 1, tool: c.tool }
        if (r.error) return { ...base, stat: c.stat, verdict: 'not checked', note: r.error }
        return { ...base, ...judge(c, r.root) }
      })
      const dates = [...new Set([...results.values()].map((r) => r.root && (r.root.data_as_of || r.root.data_through || r.root.as_of)).filter(Boolean))]
      const tally = (v) => out.filter((o) => o.verdict === v).length
      const failing = out.length - tally('pass')
      const structured = {
        all_pass: failing === 0,
        passed: tally('pass'),
        failed: failing,
        checks: out,
        data_as_of: dates.length === 1 ? dates[0] : dates.length ? dates : null,
        notes: ['Each source tool was run again just now; a number passes when the data, rounded as the answer shows it, equals it, and a percentile passes only in its named pool.', failing ? 'Fix every number that is not "pass", or take it out, before sending.' : 'Every number checked matches the data.'],
        source: 'WCE connector, Western Conference Elitists (wcehoops.com)',
      }
      const L = [failing ? `${failing} of ${out.length} numbers need fixing before this answer is sent.` : `All ${out.length} numbers match the data.`]
      for (const o of out) {
        const said = [o.claimed && o.claimed.value != null ? o.claimed.value : null, o.claimed && o.claimed.percentile != null ? `${o.claimed.percentile} pct${o.claimed.pool ? ` (${o.claimed.pool})` : ''}` : null].filter(Boolean).join(', ')
        L.push(`${o.n}. ${o.verdict.toUpperCase()}: ${o.who ? `${o.who}, ` : ''}${o.stat}${said ? ` = ${said}` : ''}${o.note ? `. ${o.note}` : ''}`)
      }
      if (structured.data_as_of) L.push(`Data through ${[].concat(structured.data_as_of).join(', ')}.`)
      return { structured, text: L.join('\n') }
    },
  }
}
