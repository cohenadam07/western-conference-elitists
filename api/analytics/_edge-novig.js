// Edge Lab — Novig, a second venue for the same bets (paper only).
//
// Novig (a CFTC-designated exchange) lists NBA player props as over/unders at half-point lines:
// "Over 24.5 points" is the same bet as Kalshi's "25+". Pregame player props carry no fee for
// either side (the market's fee.preGame.coefficient is charged only WHEN_LIVE). Its catalog and
// order books are public: no key, throttled per IP at Novig's edge.
//
// When a game is decided on Kalshi, the site reads Novig's book for every market an arm bet on,
// once, at that moment. Each bet gets a Novig twin (arm "nv:<arm>") priced at Novig's ask, kept
// only if the arm's own probability still clears the edge threshold at that price (no fee). The
// twins settle on Kalshi's result for the same threshold and are scored against Kalshi's closing
// mid, the lab's fair price. Nothing here places an order.
//
// Book semantics (docs.novig.com, "Odds Screens"): every resting order is a bid to buy one
// outcome. A bid at q on Under is liquidity for Over at 1 - q. So:
//   Over (YES) bid = best Over bid;  Over (YES) ask = 1 - best Under bid
//   Under (NO) ask = 1 - best Over bid, which is 1 - YES bid, as on Kalshi
//
// Not a function itself: Vercel skips api files that start with an underscore.

import { normName } from './_edge-markets.js'

export const NOVIG_HOST = 'https://api.novig.com'
export const NV_PREFIX = 'nv:'
export const isNovigArm = (arm) => typeof arm === 'string' && arm.startsWith(NV_PREFIX)
// Novig's market types for the lab's five stats.
export const NV_TYPE = { pts: 'POINTS', reb: 'REBOUNDS', ast: 'ASSISTS', fg3m: 'THREE_POINTERS_MADE', pra: 'POINTS_REBOUNDS_ASSISTS' }
const TYPE_STAT = Object.fromEntries(Object.entries(NV_TYPE).map(([s, t]) => [t, s]))

async function getJson(path, { deadline, timeout = 8000 } = {}) {
  const left = deadline ? deadline - Date.now() : timeout
  if (left < 1500) throw new Error('out of time before a Novig call')
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), Math.min(timeout, left - 500))
  try {
    const res = await fetch(`${NOVIG_HOST}${path}`, { signal: ctl.signal, headers: { accept: 'application/json' } })
    if (!res.ok) throw new Error(`Novig ${res.status} on ${path.split('?')[0]}`)
    return await res.json()
  } finally {
    clearTimeout(timer)
  }
}

// The player's name from a Novig description ("Saddiq Bey 13.5 POINTS"). Novig says not to parse
// descriptions; the public catalog has no participants route, so this is the fallback, and it
// only ever has to match a name the lab already has, so a miss just means no Novig twin.
export function nvPlayer(m) {
  const d = String(m?.description || '')
  const strike = String(m?.strike ?? '')
  const i = strike ? d.lastIndexOf(` ${strike} `) : -1
  return i > 0 ? d.slice(0, i).trim() : null
}

// Every open Novig NBA prop market starting within `windowMs` of the tip, keyed by
// "player|stat|k" in the lab's terms (k = strike + 0.5).
const propsCache = new Map() // one catalog read serves every game tipping within the hour, for two minutes
export async function novigProps(tipMs, opts = {}) {
  const key = Math.round(tipMs / 3600e3)
  const hit = propsCache.get(key)
  if (hit && Date.now() - hit.at < 120e3) return hit.map
  const map = await readProps(tipMs, opts)
  propsCache.set(key, { at: Date.now(), map })
  return map
}
async function readProps(tipMs, { deadline, windowMs = 3 * 3600e3 } = {}) {
  const types = Object.values(NV_TYPE).join(',')
  const out = new Map()
  let after = null
  for (let page = 0; page < 6; page++) {
    const q = `league=NBA&marketType=${types}&startsAfter=${Math.round(tipMs - windowMs)}&startsBefore=${Math.round(tipMs + windowMs)}&limit=5000${after ? `&after=${encodeURIComponent(after)}` : ''}`
    const d = await getJson(`/v3/public/catalog/markets?${q}`, { deadline })
    for (const m of d.items || []) {
      const stat = TYPE_STAT[m.marketType]
      const strike = Number(m.strike)
      const name = nvPlayer(m)
      if (!stat || !Number.isFinite(strike) || !name || m.status !== 'OPEN') continue
      const over = (m.outcomes || []).find((o) => /^over\b/i.test(o.name))
      const under = (m.outcomes || []).find((o) => /^under\b/i.test(o.name))
      if (!over || !under) continue
      out.set(`${normName(name)}|${stat}|${Math.round(strike + 0.5)}`, {
        id: m.marketId, over: over.outcomeId, under: under.outcomeId, strike, voids: m.voids || null,
        fee: Number(m.fee?.preGame?.coefficient ?? NaN), charged: m.fee?.charged || null,
      })
    }
    after = d.next
    if (!after || !(d.items || []).length) break
  }
  return out
}

// One market's best prices in YES (Over) terms, from its public book: { bid, ask, bidSize,
// askSize } (sizes in contracts), or null without a two-sided book.
export function quoteFromBook(book, mk) {
  const best = (oid) => {
    const xs = book?.orders?.[oid] || []
    let b = null
    for (const o of xs) { const p = Number(o.price); if (Number.isFinite(p) && (!b || p > b.p)) b = { p, q: Number(o.qty) || 0 } }
    return b
  }
  const o = best(mk.over), u = best(mk.under)
  if (!o || !u) return null
  const bid = o.p, ask = Math.round((1 - u.p) * 1000) / 1000
  if (!(bid > 0 && ask < 1 && ask > bid)) return null
  return { bid, ask, bidSize: o.q, askSize: u.q }
}

// Novig's quotes for the markets a game's bets are on: Map(ticker -> { id, bid, ask, bidSize,
// askSize, fee, at }). `wants` is [{ ticker, player, stat, k }]. At most `max` books, a few at a time.
export async function novigQuotes(tipMs, wants, { deadline, max = 150, concurrency = 6 } = {}) {
  const props = await novigProps(tipMs, { deadline })
  const todo = []
  const seen = new Set()
  for (const w of wants) {
    if (seen.has(w.ticker)) continue
    seen.add(w.ticker)
    const mk = props.get(`${normName(w.player)}|${w.stat}|${w.k}`)
    if (mk) todo.push({ w, mk })
  }
  const out = new Map()
  const at = new Date().toISOString()
  let i = 0
  const worker = async () => {
    while (i < Math.min(todo.length, max)) {
      const { w, mk } = todo[i++]
      try {
        const book = await getJson(`/v3/public/catalog/markets/${mk.id}/book?depth=1`, { deadline, timeout: 5000 })
        const q = quoteFromBook(book, mk)
        if (q) out.set(w.ticker, { id: mk.id, ...q, fee: Number.isFinite(mk.fee) ? mk.fee : null, charged: mk.charged, voids: mk.voids, at })
      } catch { /* one book missing is fine */ }
    }
  }
  await Promise.all(Array.from({ length: concurrency }, worker))
  return { quotes: out, listed: props.size, matched: todo.length }
}
