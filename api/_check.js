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
// Rules held by tools/savant-mcp/checknumbers.mjs:
//   - a value passes only if the data, rounded to the places the answer shows, equals it;
//   - a percentile passes only in the pool the answer names; a percentile that is right in another pool
//     fails and says which pool it belongs to; a percentile with no pool passes only with a note;
//   - a stat that is not tracked, or not in the result, is "not found", never a pass;
//   - the source tool runs with its own argument checks, once per distinct call, at most MAX_RUNS.
import { z } from 'zod'
import { READ_ONLY, SavantError, norm } from './_core.js'

const MAX_CHECKS = 25
const MAX_RUNS = 6
const NEVER_RERUN = new Set(['wce_check_numbers', 'savant_analyze'])

// "36.8%", ".574", "+1.2", "−0.1", "$12,400,000", "31" -> { n, places, percent }
export function parseClaim(v) {
  if (typeof v === 'number') {
    const s = String(v)
    return Number.isFinite(v) ? { n: v, places: s.includes('.') ? s.split('.')[1].length : 0, percent: false } : null
  }
  const s = String(v ?? '').trim().replace(/[−–]/g, '-').replace(/[$,\s]/g, '').replace(/^\+/, '')
  const m = s.match(/^(-?)(\d*)(?:\.(\d+))?(%?)(st|nd|rd|th)?$/i)
  if (!m || (!m[2] && !m[3])) return null
  return { n: Number(`${m[1]}${m[2] || '0'}${m[3] ? '.' + m[3] : ''}`), places: m[3] ? m[3].length : 0, percent: m[4] === '%' }
}

const roundTo = (x, places) => Math.round(x * 10 ** places + (x >= 0 ? 1e-9 : -1e-9)) / 10 ** places
const same = (claim, actual) => Number.isFinite(actual) && roundTo(actual, claim.places) === roundTo(claim.n, claim.places)

// A value matches as written, or as a share written as a percent (.574 true shooting as "57.4%").
function valueMatch(claim, rec) {
  const shown = parseClaim(rec.display ?? rec.shown)
  const candidates = [rec.value, shown && shown.n].filter((x) => typeof x === 'number')
  if (candidates.some((x) => same(claim, x))) return 'exact'
  if (claim.percent && candidates.some((x) => Math.abs(x) <= 1 && same(claim, x * 100))) return 'as a percent'
  return null
}

// The pools a record carries: league_percentile -> league, position_percentile -> position, percentile -> the
// result's basis ("cohort") or "shown".
function poolsOf(rec, root) {
  const out = {}
  for (const [k, v] of Object.entries(rec)) {
    if (typeof v !== 'number') continue
    if (k === 'percentile') out[norm((typeof rec.pool === 'string' && rec.pool) || root.basis || (typeof root.pool === 'string' && root.pool) || 'shown')] = v
    else if (k.endsWith('_percentile')) out[norm(k.slice(0, -'_percentile'.length))] = v
  }
  return out
}

// "vs guards", "league-wide", "among NBA wings", "position" -> the pool key it names, if any.
function poolNamed(asked, pools, root) {
  if (!asked) return null
  const a = norm(asked)
  const label = root.pools && root.pools.position_label ? norm(root.pools.position_label) : null
  const words = (s) => s.split(' ')
  for (const key of Object.keys(pools)) {
    if (a.includes(key) || words(key).every((w) => a.includes(w))) return key
    if (key === 'position' && label && (a.includes(label) || a.includes(label.replace(/s$/, '')))) return key
    if (key === 'league' && /\b(all|whole|every)\b/.test(a) && !/position|guard|wing|big/.test(a)) return key
  }
  return undefined
}

// Every object in a result, with the names of the objects around it (a leaderboard row sits in a list; a
// player's stat sits under the player).
function* walk(x, path = []) {
  if (Array.isArray(x)) { for (const v of x) yield* walk(v, path); return }
  if (!x || typeof x !== 'object') return
  yield { rec: x, path }
  for (const v of Object.values(x)) if (v && typeof v === 'object') yield* walk(v, [...path, x])
}

const NAMEY = ['name', 'player', 'team', 'id', 'fighter', 'coach', 'school', 'abbr']
const whoOf = (o) => NAMEY.map((k) => o[k]).filter((v) => typeof v === 'string' || typeof v === 'number').map((v) => norm(String(v)))
const isWho = (o, who) => whoOf(o).some((v) => v === who || (who.length > 3 && v.includes(who)))

// The records in a result that hold `stat` (for `who`, when the result lists many).
export function findStat(root, stat, who) {
  const s = norm(stat)
  const w = who ? norm(who) : null
  const rootStat = root.stat && typeof root.stat === 'object' ? [root.stat.key, root.stat.label].map(norm) : []
  const hits = []
  for (const { rec, path } of walk(root)) {
    if (w && !isWho(rec, w) && !path.some((p) => p !== root && isWho(p, w))) continue
    if ([rec.key, rec.label, rec.stat].some((k) => typeof k === 'string' && norm(k) === s) && 'value' in rec) hits.push({ rec, path, kind: 'stat' })
    else if (rootStat.includes(s) && 'value' in rec && rec !== root.stat && (!w || isWho(rec, w))) hits.push({ rec, path, kind: 'stat' })
    else {
      const k = Object.keys(rec).find((k) => norm(k) === s && (typeof rec[k] === 'number' || typeof rec[k] === 'string'))
      if (k) hits.push({ rec: { value: rec[k], display: rec[k] }, path: [...path, rec], kind: 'field' })
    }
  }
  // A stat's own record (with its percentiles) before a bare field of the same name.
  return [...hits.filter((h) => h.kind === 'stat'), ...hits.filter((h) => h.kind !== 'stat')]
}

function judge(check, root) {
  const out = { stat: check.stat, who: check.who || null, claimed: { value: check.value ?? null, percentile: check.percentile ?? null, pool: check.pool || null } }
  const notTracked = Array.isArray(root.not_tracked) && root.not_tracked.some((t) => norm(typeof t === 'string' ? t : t.key || t.label) === norm(check.stat))
  if (notTracked) return { ...out, verdict: 'not tracked', note: 'The data lists this stat as not tracked for this season: say so, never a number.' }
  const hits = findStat(root, check.stat, check.who)
  if (!hits.length) return { ...out, verdict: 'not found', note: `No "${check.stat}"${check.who ? ` for ${check.who}` : ''} in what ${check.tool} returns for these arguments. Use the stat's key or label as the result writes it.` }
  // Without who, only the result's own subject counts: the shallowest records, and never one row among many
  // (a leaderboard's rows, a profile's comps), where a wrong number could match someone else's.
  let pool = hits
  if (!check.who) {
    const depth = Math.min(...hits.map((h) => h.path.length))
    pool = hits.filter((h) => h.path.length === depth)
    const owners = new Set(pool.map((h) => whoOf(h.rec).join('|')).filter(Boolean))
    if (owners.size > 1) return { ...out, verdict: 'not found', note: `Several rows in this result hold "${check.stat}": say whose with who.` }
  }
  // A stat can sit in more than one record (season and recent window, a card and its contract): the one whose value matches wins.
  const claim = check.value == null ? null : parseClaim(check.value)
  if (check.value != null && !claim) return { ...out, verdict: 'not found', note: `"${check.value}" is not a number this tool can read.` }
  const scored = pool.map((h) => ({ ...h, how: claim ? valueMatch(claim, h.rec) : 'exact' }))
  const ranked = check.percentile != null ? [...scored.filter((h) => Object.keys(poolsOf(h.rec, root)).length), ...scored.filter((h) => !Object.keys(poolsOf(h.rec, root)).length)] : scored
  const pick = ranked.find((h) => h.how) || ranked[0]
  const rec = pick.rec
  const pools = poolsOf(rec, root)
  const actual = { value: rec.value ?? null, display: rec.display ?? rec.shown ?? null, percentiles: pools }
  if (rec.low_sample) actual.low_sample = true
  const notes = []
  let ok = true
  if (claim) {
    if (!pick.how) { ok = false; notes.push(`The data says ${actual.display ?? rec.value}, not ${check.value}.`) }
    else if (pick.how === 'as a percent') notes.push(`Same number, written as a percent (the data shows ${actual.display ?? rec.value}).`)
  }
  if (check.percentile != null) {
    const p = parseClaim(check.percentile)
    const keys = Object.keys(pools)
    if (!p || !keys.length) { ok = false; notes.push(keys.length ? `"${check.percentile}" is not a percentile.` : 'This result has no percentile for that stat.') }
    else {
      const named = poolNamed(check.pool, pools, root)
      const matching = keys.filter((k) => Math.round(pools[k]) === Math.round(p.n))
      if (named) {
        if (Math.round(pools[named]) !== Math.round(p.n)) {
          ok = false
          notes.push(matching.length ? `${p.n} is the ${matching.join(' or ')} percentile; ${named} is ${pools[named]}.` : `The ${named} percentile is ${pools[named]}, not ${p.n}.`)
        }
      } else if (check.pool) {
        ok = false; notes.push(`"${check.pool}" is not one of this result's pools (${keys.join(', ')}).`)
      } else if (!matching.length) {
        ok = false; notes.push(`No pool has ${p.n}: ${keys.map((k) => `${k} ${pools[k]}`).join(', ')}.`)
      } else notes.push(`Name the pool: ${p.n} is the ${matching.join(' or ')} percentile.`)
    }
  }
  if (rec.low_sample) notes.push('Low sample: the answer must say so.')
  return { ...out, verdict: ok ? 'pass' : 'wrong', actual, ...(notes.length ? { note: notes.join(' ') } : {}) }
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
