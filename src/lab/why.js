// The "why you should care" light bulb in the Lab (public/wce-why.js, WHY-CARE.md). A Lab stat is the same number as on its
// Savant page, so it opens the same card. This says which one; tools/lab/check.mjs fails on a stat nobody has sorted.

const PAGE = {
  nba: { player: 'nba', team: 'nba.tm', coach: 'bcs', gm: 'gm' },
  nfl: { player: 'nfl', team: 'nfl.tm', coach: 'nflc', caller: 'nflc' },
  cbb: { player: 'cbb', team: 'cbb.tm', coach: 'cbcs' },
  cfb: { player: 'cfb', team: 'cfb' },
  ufc: { player: 'ufc' },
}

// the same number under another name on its own page
const SAME = {
  'nba.sv': 'nba.allsavant', 'nba.sv100': 'nba.allsavant', 'cfb.sav': 'cfb.value', 'cfb.rating': 'cfb.power',
  'gm.trades': 'gm.trades_out', 'gm.re_signing': 'gm.resign', 'gm.coach_hiring': 'gm.coach',
  'intl.tm_net': 'intl.team', 'intl.tm_adjo': 'intl.team', 'intl.tm_adjd': 'intl.team',
}

/** The card a Lab stat opens, as "page.stat". One that isn't ours has no card, and its bulb shows nothing. */
export function whyKey(sport, entity, stat) {
  const page = sport === 'intl' ? (/_team$/.test(entity) ? 'intl.tm' : 'intl') : (PAGE[sport] || {})[entity]
  if (!page) return null
  const key = page.endsWith('.tm') ? `${page}_${stat}` : `${page}.${stat}`
  return SAME[key] || key
}

/** The bulb and its cards come from the site's one file, fetched the first time the Lab opens. */
export function loadWhy() {
  if (window.wceWhy || document.querySelector('script[src="/wce-why.js"]')) return
  const s = document.createElement('script')
  s.src = '/wce-why.js'; s.async = true
  document.head.appendChild(s)
}
