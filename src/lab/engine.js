// WCE Lab engine: loading, pools, percentiles, filters, custom stats, links.
//
// The Lab never makes a number up. Values come from lab-data/ (scripts/lib/lab-data.mjs), which
// reshapes what the Savant pages already publish. The only arithmetic here is ranking (the
// pages' midrank percentile) and the reader's own custom stats, which are always labelled as
// theirs. tools/lab/check.mjs runs these same functions against the published percentiles.

export const SPORT_ORDER = ['nba', 'cbb', 'nfl', 'cfb', 'intl', 'ufc']
export const SPORT_NAMES = { nba: 'NBA', cbb: 'College hoops', nfl: 'NFL', cfb: 'College football', intl: 'International basketball', ufc: 'UFC' }

// ---- loading ------------------------------------------------------------------------------

const cache = new Map()

// Season files ship gzipped. On the site Vercel sends them with Content-Encoding: gzip and the
// browser unpacks them; a plain static server sends the raw bytes, so unpack those here.
async function readMaybeGz(res) {
  const buf = new Uint8Array(await res.arrayBuffer())
  if (buf[0] === 0x1f && buf[1] === 0x8b && typeof DecompressionStream !== 'undefined') {
    const stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))
    return JSON.parse(await new Response(stream).text())
  }
  return JSON.parse(new TextDecoder().decode(buf))
}

export function loadJson(url) {
  if (cache.has(url)) return cache.get(url)
  const p = (globalThis.window?.wceLoad ? window.wceLoad.fetch : fetch)(url).then((r) => {
    if (!r.ok) throw new Error(`${url}: ${r.status}`)
    return readMaybeGz(r)
  })
  p.catch(() => cache.delete(url))
  cache.set(url, p)
  return p
}

export const loadIndex = () => loadJson('/lab-data/index.json')
export const loadMeta = (sport) => loadJson(`/lab-data/${sport}/meta.json`)
const wholeSeason = new Map()
// `more`: also the stats an entity keeps in a second file (E.more: NBA's per-$1M stats), fetched only when one is in use
export function loadSeason(sport, entity, season, more) {
  const at = `/lab-data/${sport}/${entity}/${season}`, base = loadJson(at + '.json.gz')
  if (!more || !more.seasons.includes(season)) return base
  const key = at + more.name
  if (!wholeSeason.has(key)) {
    const p = Promise.all([base, loadJson(`${at}.${more.name}.json.gz`)]).then(([d, x]) => withMore(d, x))
    p.catch(() => wholeSeason.delete(key))
    wholeSeason.set(key, p)
  }
  return wholeSeason.get(key)
}
export const withMore = (d, x) => ({ ...d, more: true, v: { ...d.v, ...x.v }, lo: { ...d.lo, ...x.lo }, ord: { ...d.ord, ...x.ord } })
// Which second file a view needs, if any: a stat in it shown, charted or inside one of the reader's own stats.
export function moreFor(E, keys, customs = []) {
  const m = E.more
  if (!m) return null
  const mine = customs.filter((c) => keys.includes(c.key)).flatMap((c) => (c.kind === 'formula' ? String(c.expr || '').toLowerCase().match(/[a-z_][a-z0-9_]*/g) || [] : (c.parts || []).map((p) => p.key)))
  return [...keys, ...mine].some((k) => String(k).startsWith(m.prefix)) ? m : null
}

// ---- numbers ------------------------------------------------------------------------------

export const miss = (v) => v == null || (typeof v === 'number' && !Number.isFinite(v))

function lowerBound(a, v) { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < v) lo = m + 1; else hi = m } return lo }
function upperBound(a, v) { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] <= v) lo = m + 1; else hi = m } return lo }

// The Savant pages' percentile: midrank within a pool sorted ascending, flipped when lower is
// better, rounded and held to 1..99. null when the pool has fewer than two values.
// rule 'rhe' is International Savant's: Python's round (half to even), not held to 1..99, any pool size
const rhe = (x) => { const f = Math.floor(x), r = x - f; if (Math.abs(r - 0.5) < 1e-9) return f % 2 === 0 ? f : f + 1; return Math.round(x) }
export function percentile(v, sorted, lower, rule) {
  const n = sorted.length
  if (miss(v) || n < (rule === 'rhe' || rule === 'below' || rule === 'rank' ? 1 : 2)) return null
  const less = lowerBound(sorted, v)
  const eq = upperBound(sorted, v) - less
  // NBA Savant team pages: the bar under each rank, 100 x (n - rank) / (n - 1), ties sharing the
  // better rank (savant-teams.js statRow)
  if (rule === 'rank') return n < 2 ? 50 : Math.round((100 * (lower ? n - 1 - less : less + eq - 1)) / (n - 1))
  // GM Savant: the share of the pool strictly below, over n - 1, 0 to 100 (build_page.py pct())
  if (rule === 'below') return rhe((100 * (lower ? n - less - eq : less)) / Math.max(1, n - 1))
  let pct = (100 * (less + 0.5 * eq)) / n
  if (lower) pct = 100 - pct
  if (rule === 'rhe') return rhe(pct)
  if (rule === 'rhe99') return Math.max(1, Math.min(99, rhe(pct)))
  return Math.max(1, Math.min(99, Math.round(pct)))
}

export const ordinal = (n) => {
  const t = n % 100
  if (t >= 11 && t <= 13) return n + 'th'
  return n + ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th')
}

const word = (p) => (p >= 82 ? 'elite' : p >= 62 ? 'high' : p >= 40 ? 'avg' : 'low')
const mmss = (sec) => { sec = Math.round(sec); return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0') }
const inFt = (n) => { const t = Math.round(n), f = Math.floor(t / 12); return f + "'" + (t - f * 12) + '"' }

function signed(v, dp, plus, strip) {
  const mag = Math.abs(v).toFixed(dp)
  const body = strip ? mag.replace(/^0/, '') : mag
  if (!/[1-9]/.test(mag)) return body
  return (v < 0 ? '\u2212' : plus ? '+' : '') + body
}

// A number on a chart's axis: as the stat prints it, except round dollars, which drop the decimal ($20M, $0).
export function axis(stat, v) {
  if (stat.unit !== 'usd' && stat.unit !== 'usds') return stat.fmt(v)
  const a = Math.abs(v)
  return a < 500 ? '$0' : a >= 1e6 && a % 1e6 < 1 ? (v < 0 ? '\u2212' : '') + '$' + Math.round(a / 1e6) + 'M' : fmt('usd', v)
}

// The pages' fmt(): how each unit prints.
export function fmt(unit, v, pct) {
  if (miss(v)) return '—'
  switch (unit) {
    case 'pct3': return (v < 0 ? '−' : '') + '.' + String(Math.round(Math.abs(v) * 1000)).padStart(3, '0')
    case 'pct1': return (+v).toFixed(1) + '%'
    case 'num1': return (+v).toFixed(1)
    case 'num2': return (+v).toFixed(2)
    case 'num3': return (v < 0 ? '−' : '') + Math.abs(+v).toFixed(3).replace(/^0/, '')
    case 'num0': return String(Math.round(v))
    case 'sgn': return (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(1) + '%'
    case 'snum': return (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(1)
    case 'word': return pct == null ? '—' : word(pct)
    case 'wnum': return pct == null ? (+v).toFixed(1) : word(pct) + ' (' + (+v).toFixed(1) + ')'
    case 'wsgn': { const s = (v >= 0 ? '+' : '−') + Math.abs(+v).toFixed(1); return pct == null ? s : word(pct) + ' (' + s + ')' }
    case 'ftin': return inFt(v)
    case 'lb': return String(Math.round(v))
    case 'sec': return (+v).toFixed(1) + 's'
    case 'inch': return (+v).toFixed(1) + '"'
    // NFL Savant's own printing (football-savant.html fmt): sign after rounding, no leading zero on .xxx
    case 'f1': return signed(v, 1, false, false)
    case 'f2': return signed(v, 2, false, false)
    case 'f3': return signed(v, 3, false, true)
    case 'fs1': return signed(v, 1, true, false)
    case 'fs3': return signed(v, 3, true, true)
    case 'fsec': return (+v).toFixed(2) + 's'
    case 'flb': return Math.round(v) + ' lb'
    case 'sg1': case 'sg2': case 'sg3': { const dp = +unit[2]; return Math.abs(v) < 0.5 * Math.pow(10, -dp) ? (0).toFixed(dp) : (v > 0 ? '+' : '\u2212') + Math.abs(v).toFixed(dp) }
    case 'pct2': return (+v).toFixed(2) + '%'
    case 'per70': return (v * 70).toFixed(1)
    case 'per75': return (v * 75).toFixed(1)
    case 'pct0': return Math.round(v) + '%'
    case 'us2': return signed(v, 2, true, false)
    case 'mins': return mmss(v * 60)
    case 'sgnm': return (v < 0 ? '\u2212' : '+') + mmss(Math.abs(v) * 60)
    case 'uin': return (+v).toFixed(0) + '"'
    // GM Savant's own printing (gm page app.js sgn / num / money)
    case 'gsgn': return (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(Math.round(v)).toLocaleString('en-US')
    case 'x100': return (v * 100).toFixed(1)
    case 'gnum': return Math.round(v).toLocaleString('en-US')
    // NBA salaries and worth, as NBA Savant's leaderboard prints them, and what each $1M bought (savant-paid-tab.js amount())
    case 'usd': case 'usds': {
      const a = Math.abs(v), t = '$' + (a >= 1e6 ? (a / 1e6).toFixed(1) + 'M' : Math.round(a / 1e3) + 'K')
      return (unit === 'usds' ? (v >= 0 ? '+' : '\u2212') : v < 0 ? '\u2212' : '') + t
    }
    case 'per1m': { const a = Math.abs(v); return (v < 0 && a >= 0.005 ? '\u2212' : '') + (a >= 100 ? Math.round(a).toLocaleString('en-US') : a >= 1 ? a.toFixed(1) : a >= 0.005 ? a.toFixed(2) : '0') }
    case 'money': return '$' + (v / 1e6).toFixed(1) + 'M'
    case 'custom': return Math.abs(v) >= 100 ? (+v).toFixed(0) : Math.abs(v) >= 10 ? (+v).toFixed(1) : (+v).toFixed(2)
  }
  return String(v)
}

// The house percentile ramp: blue (low) → grey → red (high).
export function colorAt(p) {
  if (p == null) return '#C2C0B6'
  const LO = [28, 78, 134], MID = [194, 192, 182], HI = [188, 58, 44]
  const mix = (a, b, u) => [0, 1, 2].map((i) => Math.round(a[i] + (b[i] - a[i]) * u))
  const t = Math.max(0, Math.min(100, p)) / 100
  const c = t < 0.5 ? mix(LO, MID, t / 0.5) : mix(MID, HI, (t - 0.5) / 0.5)
  return `rgb(${c[0]},${c[1]},${c[2]})`
}

// ---- stats --------------------------------------------------------------------------------

const startYear = (s) => parseInt(String(s), 10) || 0
// A season key that is not a year (UFC's windows) spans every year, so nothing is "not tracked"
export const trackedIn = (stat, season) => !stat.since || !/^\d/.test(String(season)) || startYear(season) >= startYear(stat.since)

// A stat's value column for one season and window, with the season-in-progress estimate laid
// over the raw number when the reader asks for settled numbers.
export function column(d, key, { window = 'season', settled = false } = {}) {
  if (window !== 'season') return (d.w && d.w[window] && d.w[window].v[key]) || null
  const raw = d.v[key]
  if (!raw) return null
  if (!settled || !d.est || !d.est[key]) return raw
  const est = d.est[key]
  return raw.map((x, i) => (miss(est[i]) ? x : est[i]))
}

export function lowSet(d, key, window = 'season') {
  const src = window === 'season' ? d.lo : d.w && d.w[window] && d.w[window].lo
  return new Set((src && src[key]) || [])
}

// ---- custom stats -------------------------------------------------------------------------
//
// Two kinds, both always shown as the reader's own:
//   blend:   a weighted average of percentiles in the chosen pool, 0-100 ("my two-way score")
//   formula: arithmetic on values, + − × ÷ and brackets ("pts / tov")

const TOKEN = /\s*(?:(\d+\.?\d*|\.\d+)|([a-z_][a-z0-9_]*)|(.))/gy

export function parseFormula(src, known) {
  const toks = []
  TOKEN.lastIndex = 0
  let m
  const s = String(src || '').toLowerCase()
  while (TOKEN.lastIndex < s.length && (m = TOKEN.exec(s))) {
    if (m[1]) toks.push({ t: 'n', v: +m[1] })
    else if (m[2]) {
      if (!known(m[2])) throw new Error(`"${m[2]}" is not a stat key`)
      toks.push({ t: 'k', v: m[2] })
    } else if (m[3] && m[3].trim()) {
      if (!'+-*/()×÷−'.includes(m[3])) throw new Error(`"${m[3]}" is not allowed`)
      toks.push({ t: 'o', v: { '×': '*', '÷': '/', '−': '-' }[m[3]] || m[3] })
    }
  }
  let i = 0
  const peek = () => toks[i]
  const take = () => toks[i++]
  function expr() { let a = term(); while (peek() && (peek().v === '+' || peek().v === '-') && peek().t === 'o') { const op = take().v; const b = term(); a = { op, a, b } } return a }
  function term() { let a = unary(); while (peek() && (peek().v === '*' || peek().v === '/') && peek().t === 'o') { const op = take().v; const b = unary(); a = { op, a, b } } return a }
  function unary() { if (peek() && peek().t === 'o' && peek().v === '-') { take(); return { op: 'neg', a: unary() } } return atom() }
  function atom() {
    const t = take()
    if (!t) throw new Error('the formula ends too soon')
    if (t.t === 'n') return { n: t.v }
    if (t.t === 'k') return { k: t.v }
    if (t.v === '(') { const e = expr(); const c = take(); if (!c || c.v !== ')') throw new Error('a bracket is not closed'); return e }
    throw new Error(`unexpected "${t.v}"`)
  }
  if (!toks.length) throw new Error('the formula is empty')
  const tree = expr()
  if (i < toks.length) throw new Error(`unexpected "${toks[i].v}"`)
  return tree
}

export function formulaKeys(tree, out = new Set()) {
  if (!tree) return out
  if (tree.k) out.add(tree.k)
  if (tree.a) formulaKeys(tree.a, out)
  if (tree.b) formulaKeys(tree.b, out)
  return out
}

export function evalFormula(tree, get) {
  if (tree.n != null) return tree.n
  if (tree.k) { const v = get(tree.k); return miss(v) ? null : v }
  const a = evalFormula(tree.a, get)
  if (tree.op === 'neg') return a == null ? null : -a
  const b = evalFormula(tree.b, get)
  if (a == null || b == null) return null
  switch (tree.op) {
    case '+': return a + b
    case '-': return a - b
    case '*': return a * b
    case '/': return b === 0 ? null : a / b
  }
  return null
}

// ---- the table model ----------------------------------------------------------------------

// Every pool is the season's QUALIFIED rows with a value, as on the cards. `pos` narrows it to
// one position. `cohort` uses the reader's filtered rows instead.
export function makeRanker(d, stats, opts) {
  const { window = 'season', settled = false, customs = [] } = opts
  const byKey = new Map(stats.map((s) => [s.key, s]))
  const colCache = new Map()
  const poolCache = new Map()
  const customDefs = new Map(customs.map((c) => [c.key, c]))

  function values(key) {
    if (colCache.has(key)) return colCache.get(key)
    let col = null
    const c = customDefs.get(key)
    if (c) col = customColumn(c)
    else col = column(d, key, { window, settled })
    colCache.set(key, col)
    return col
  }
  // xp: rows a stat leaves out of every pool and does not rank (CBB RAPM under its floor)
  const xpCache = new Map()
  const outOf = (key) => { if (!xpCache.has(key)) xpCache.set(key, new Set((d.xp && d.xp[key]) || [])); return xpCache.get(key) }
  const settledOn = (key) => settled && d.in_progress && d.est && d.est[key] && window === 'season'
  function lowerOf(key) { const c = customDefs.get(key); if (c) return false; const s = byKey.get(key); return !!(s && s.lower) }

  // ord: where a row sorts and ranks when that is not its value (a loss per $1M ranks by the size of the loss)
  const ordCache = new Map()
  function order(key) {
    if (!ordCache.has(key)) {
      const col = values(key), by = window === 'season' && !customDefs.has(key) && d.ord && d.ord[key]
      ordCache.set(key, by && col ? col.map((x, i) => (miss(by[i]) ? x : by[i])) : col)
    }
    return ordCache.get(key)
  }

  function sortedPool(key, pool, cohort) {
    const id = key + '|' + pool + (pool === 'cohort' ? '' : '')
    if (pool !== 'cohort' && poolCache.has(id)) return poolCache.get(id)
    const col = order(key)
    const out = {}
    if (col) {
      if (pool === 'cohort') {
        const a = []
        const ex = outOf(key)
        for (const i of cohort) if (!miss(col[i]) && !ex.has(i)) a.push(col[i])
        a.sort((x, y) => x - y)
        out.all = a
      } else {
        // `grp` (UFC: sex) splits the league pool: a fighter is ranked against his own group
        const byGrp = {}
        const byPos = {}
        const ex = outOf(key)
        for (let i = 0; i < col.length; i++) {
          if (!d.q[i] || miss(col[i]) || ex.has(i)) continue
          const g = d.grp ? d.grp[i] : ''
          ;(byGrp[g] || (byGrp[g] = [])).push(col[i])
          ;(byPos[d.pos[i]] || (byPos[d.pos[i]] = [])).push(col[i])
        }
        // poolDefs: a wider pool some rows rank in ({ DL: ['EDGE', 'IDL'], '*': ['*'] }), as a
        // page widens a thin position
        for (const [g, list] of Object.entries(d.poolDefs || {})) {
          const a = []
          for (let i = 0; i < col.length; i++) if (d.q[i] && !miss(col[i]) && !ex.has(i) && (list.includes('*') || list.includes(d.pos[i]))) a.push(col[i])
          byPos[g] = a
        }
        for (const k of Object.keys(byGrp)) byGrp[k].sort((x, y) => x - y)
        for (const k of Object.keys(byPos)) byPos[k].sort((x, y) => x - y)
        out.byGrp = byGrp
        out.byPos = byPos
      }
    }
    if (pool !== 'cohort') poolCache.set(id, out)
    return out
  }

  function pct(key, i, pool, cohort) {
    const col = order(key)
    if (!col || miss(col[i]) || outOf(key).has(i)) return null
    // a stat with one pool of its own (the CBB player rating) is never ranked inside a position
    if (pool === 'pos' && byKey.has(key) && byKey.get(key).pool === 'league') pool = 'league'
    // stored percentiles (International): used as published, raw values only
    if (pool !== 'cohort' && d.pc && d.pc[pool] && d.pc[pool][key] && !settledOn(key)) return d.pc[pool][key][i]
    const sp = sortedPool(key, pool === 'pos' ? 'league' : pool, cohort)
    const arr = pool === 'pos' ? sp.byPos && sp.byPos[d.pg ? d.pg[i] : d.pos[i]]
      : pool === 'cohort' ? sp.all
      : sp.byGrp && sp.byGrp[d.grp ? d.grp[i] : '']
    return arr ? percentile(col[i], arr, lowerOf(key), d.rule) : null
  }

  function customColumn(c) {
    const n = d.id.length
    if (c.kind === 'formula') {
      let tree
      try { tree = parseFormula(c.expr, (k) => byKey.has(k)) } catch { return null }
      const keys = [...formulaKeys(tree)]
      const cols = Object.fromEntries(keys.map((k) => [k, values(k)]))
      const out = new Array(n)
      for (let i = 0; i < n; i++) out[i] = evalFormula(tree, (k) => (cols[k] ? cols[k][i] : null))
      return out
    }
    // blend: weighted mean of percentiles in the stated pool; a row missing any part is blank
    const parts = (c.parts || []).filter((p) => byKey.has(p.key) && p.w)
    if (!parts.length) return null
    const tw = parts.reduce((a, p) => a + Math.abs(p.w), 0)
    const out = new Array(n).fill(null)
    for (let i = 0; i < n; i++) {
      let s = 0
      let ok = true
      for (const p of parts) {
        const q = pct(p.key, i, c.pool === 'pos' ? 'pos' : 'league')
        if (q == null) { ok = false; break }
        s += p.w * q
      }
      out[i] = ok ? Math.round((s / tw) * 10) / 10 : null
    }
    return out
  }

  return { values, order, pct, lowerOf, byKey }
}

// Filters: everything the reader narrowed to. Returns row indexes.
export function filterRows(d, f) {
  const out = []
  const minCol = f.minKey && f.minVal ? d.v[f.minKey] : null
  for (let i = 0; i < d.id.length; i++) {
    if (f.qualOnly && !d.q[i]) continue
    if (f.pos && f.pos !== 'All' && d.pos[i] !== f.pos) continue
    if (f.team && d.team[i] !== f.team) continue
    if (f.conf && d.conf && d.conf[i] !== f.conf) continue
    // starter (1) or bench (0); a man whose starts are not on file is neither, never a guess (scripts/lib/lab-roles.mjs)
    if (f.role && !(d.role && d.role[i] === (f.role === 's' ? 1 : 0))) continue
    // an age or experience filter drops rows with none listed (in JS null <= 22 is true)
    if ((f.ageMin != null || f.ageMax != null) && (!d.age || miss(d.age[i]))) continue
    if (f.ageMin != null && !(d.age[i] >= f.ageMin)) continue
    if (f.ageMax != null && !(d.age[i] <= f.ageMax)) continue
    if ((f.expMin != null || f.expMax != null) && (!d.exp || miss(d.exp[i]))) continue
    if (f.expMin != null && !(d.exp[i] >= f.expMin)) continue
    if (f.expMax != null && !(d.exp[i] <= f.expMax)) continue
    if (minCol && miss(minCol[i])) continue
    if (minCol && !(minCol[i] >= f.minVal)) continue
    if (f.search) { const q = norm(f.search); if (!norm(d.name[i]).includes(q) && !norm(d.team[i]).includes(q)) continue }
    out.push(i)
  }
  return out
}

// Starters or bench: what the Lab says about a list held to one. `rest` is how many men the other filters let through
// whose starts are not on file; `none`: the seasons in range with no roles at all.
export const ROLES = [['', 'Everyone'], ['s', 'Starters'], ['b', 'Bench']]
export function roleLine(files, seasons, filters) {
  if (!filters.role) return ''
  const has = seasons.filter((s) => files[s] && files[s].role), none = seasons.filter((s) => files[s] && !files[s].role)
  const rest = has.reduce((n, s) => n + filterRows(files[s], { ...filters, role: '' }).filter((i) => files[s].role[i] == null).length, 0)
  const said = filters.role === 'b' ? 'Bench only: came off the bench in more games than he started' : 'Starters only: started at least half of his games'
  const left = rest ? `. ${rest} left out: not enough starting lineups on file to say` : ''
  return said + left + (none.length ? `. ${none.length > 2 ? `${none.length} seasons` : none.join(' and ')} left out: starts not on file` : '')
}
// beside a name while a role is picked: the games behind it
export const roleTag = (d, i) => (d.role && d.role[i] != null && d.gg[i] ? `started ${d.gs[i]} of ${d.gg[i]}` : null)

export const norm = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')

// ---- the page's own choices (src/pages/Lab.jsx) ------------------------------------------

// Stats a blend can use: context stats (how much, not good or bad) are not in its menus.
export const blendable = (stats) => stats.filter((s) => !s.ctx)
// What a new blend opens with: True Shooting and Usage where both can be picked, else the first ones that can.
export function blendDefaults(stats) {
  const list = blendable(stats)
  const want = ['ts', 'usg'].filter((k) => list.some((s) => s.key === k))
  for (const s of list) if (want.length < 2 && !want.includes(s.key)) want.push(s.key)
  return want.slice(0, 2).map((key) => ({ key, w: 1 }))
}

// The reader's own stats, each with a number that stays his (k), so deleting one never renames another. A link from
// before k numbers them by place, which is what its my1, my2 meant.
export const MAX_CUSTOMS = 6
export const withIds = (cx) => (Array.isArray(cx) ? cx : []).map((c, i) => ({ ...c, k: c.k || i + 1 }))
// Add a stat, or replace the one at idx. null when the list is full.
export function saveCustom(cx, stat, idx) {
  const list = withIds(cx)
  if (idx != null && list[idx]) { const k = list[idx].k; list[idx] = { ...stat, k }; return { cx: list, key: 'my' + k } }
  if (list.length >= MAX_CUSTOMS) return null
  const k = Math.max(0, ...list.map((c) => c.k)) + 1
  return { cx: [...list, { ...stat, k }], key: 'my' + k }
}

// Finds a player's row in a season's file by id and position (CFB lists a returner twice: his slot, and RET), else by
// id alone, his first row: a player whose position changed between seasons still has those seasons.
export function rowFinder(d) {
  const m = new Map()
  d.id.forEach((id, i) => { m.set(id + '|' + d.pos[i], i); if (!m.has(id)) m.set(id, i) })
  return (id, pos) => (m.has(id + '|' + pos) ? m.get(id + '|' + pos) : m.get(id))
}
// The same for Careers, which has only his id: his first row that has the stat, at `pos` when one is asked for and he
// has a row there.
export function rowWith(d, col, id, pos) {
  let mine = d.id.flatMap((x, i) => (x === id ? [i] : []))
  if (pos && mine.some((i) => d.pos[i] === pos)) mine = mine.filter((i) => d.pos[i] === pos)
  return mine.find((i) => col && !miss(col[i])) ?? mine[0] ?? null
}

// Then vs now: a man's value in the earlier season, null when he has none or (with "qualified only" on) did not qualify.
export function earlierValue(d, col, qualOnly) {
  const find = rowFinder(d)
  return (id, pos) => { const j = find(id, pos); return j == null || !col || miss(col[j]) || (qualOnly && !d.q[j]) ? null : col[j] }
}

// At most n of a ranked list, spread evenly from first to last, so a picture of everyone keeps its shape.
export function spread(list, n) {
  if (list.length <= n) return list
  return Array.from({ length: n }, (_, i) => list[Math.round((i * (list.length - 1)) / (n - 1))])
}

// The best three qualified men by a stat, best first, by id (a man listed twice counts once).
export function bestThree(d, col, lower, pos) {
  const rows = col.map((v, i) => [v, i]).filter(([v, i]) => !miss(v) && d.q[i] && (!pos || d.pos[i] === pos))
  rows.sort((a, b) => (lower ? a[0] - b[0] : b[0] - a[0]))
  return [...new Set(rows.map(([, i]) => d.id[i]))].slice(0, 3)
}

// "2025-26" and "2026" both read '26 beside a name
export const seasonTag = (s) => (/^\d{4}-\d{2}$/.test(s) ? "'" + s.slice(5) : /^\d{4}$/.test(s) ? "'" + s.slice(2) : String(s))

// ---- links --------------------------------------------------------------------------------

const LIST = ['c', 'hl']
export function encodeState(st) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(st)) {
    if (v == null || v === '' || v === false) continue
    if (k === 'cx') { if (v.length) q.set('cx', btoa(unescape(encodeURIComponent(JSON.stringify(v)))).replace(/=+$/, '')); continue }
    if (Array.isArray(v)) { if (v.length) q.set(k, v.join(',')); continue }
    q.set(k, v === true ? '1' : String(v))
  }
  return q.toString()
}

export function decodeState(search) {
  const q = new URLSearchParams(search)
  const st = {}
  for (const [k, v] of q.entries()) {
    if (k === 'cx') { try { st.cx = JSON.parse(decodeURIComponent(escape(atob(v)))) } catch { st.cx = [] } continue }
    st[k] = LIST.includes(k) ? v.split(',').filter(Boolean) : v
  }
  return st
}

// ---- which end comes first ------------------------------------------------------------------

// Rows ranked best first, each with its place (n, counted from the top), turned around when the
// reader wants the other end first. The place stays his real one: last of 438 is 438, not 1.
export function listOrder(ranked, flip) {
  const rows = ranked.map((r, i) => ({ ...r, n: i + 1 }))
  return flip ? rows.reverse() : rows
}

// The two ends in words: best and worst where the stat has a good end, high and low where it only
// says how much (a context stat, or a reader's own formula).
export function endWords(stat) {
  if (!stat || (!stat.ctx && !(stat.custom && stat.custom.kind !== 'blend'))) return ['Best first', 'Worst first']
  return stat.lower ? ['Lowest first', 'Highest first'] : ['Highest first', 'Lowest first']
}

// ---- CSV ----------------------------------------------------------------------------------

// A stat's number for a spreadsheet: plain digits, in the unit the page prints, no sign, percent or word added.
export function csvNumber(unit, v) {
  if (miss(v)) return ''
  if (typeof v !== 'number') return v
  return +(v * ({ per70: 70, per75: 75, x100: 100 }[unit] || 1)).toFixed(4)
}

export function toCSV(head, rows) {
  const cell = (x) => { const s = x == null ? '' : String(x); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s }
  return [head, ...rows].map((r) => r.map(cell).join(',')).join('\n')
}

// ---- photos -------------------------------------------------------------------------------

// A row's photo: the file's own img, else its photo key through the entity's templates (see
// scripts/lib/lab-faces.mjs, which writes both and holds the same rule). null means no photo on
// the row's own Savant page either; the Lab then draws a plain silhouette or shield.
export function faceUrl(faces, k) {
  if (!faces || !k) return null
  for (const [pre, tpl] of faces) if (String(k).startsWith(pre)) return tpl.replace('{k}', String(k).slice(pre.length))
  return null
}
export function faceOf(E, d, i) {
  if (d.img && d.img[i]) return d.img[i]
  return faceUrl(E.faces, d.hk && d.hk[i])
}
