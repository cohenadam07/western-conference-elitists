/* savant-cbb.js — CBB Savant's arithmetic: one copy, for the page and the connector.
   The page loads it with a script tag; api/_cbb.js and tools/savant-cbb/check.mjs import it. Every
   percentile on the site comes from pct() over pool(), so a connector answer cannot disagree with
   the card. Percentiles use NBA Savant's rule: 100 × (below + half of ties) ÷ n. */
(function (root, factory) {
  root.SavantCBB = factory()
})(typeof self !== 'undefined' ? self : globalThis, function () {
  'use strict'
  const COL = { id: 0, name: 1, team: 2, pos: 3, cls: 4, age: 5, ht: 6, wt: 7, gp: 8, gs: 9, min: 10, qual: 11, conf: 12, head: 13, jersey: 14, home: 15, stars: 16, rrank: 17, hs: 18 }
  const ok = (v) => v !== null && v !== undefined && Number.isFinite(+v)
  /* The surname, never a suffix: "Patrick Ngongba II" is Ngongba, "Deron Rippey Jr." is Rippey, and "Wesley Cardet, Jr."
     is Cardet, not "Cardet," (until Dec 2026 his units read "Joseph, Floyd, Cardet,, Pierre, Essandoko"). */
  const SUFFIX = /^(jr|sr|ii|iii|iv|v)\.?$/i
  function surname(name) {
    const w = String(name || '').trim().split(/\s+/)
    while (w.length > 1 && SUFFIX.test(w[w.length - 1])) w.pop()
    return (w[w.length - 1] || '').replace(/,+$/, '')
  }

  function pct(values, v, lower) {
    if (!ok(v) || !values.length) return null
    let less = 0, eq = 0
    for (const x of values) { if (x < v) less++; else if (x === v) eq++ }
    const p = 100 * (less + 0.5 * eq) / values.length
    return Math.max(1, Math.min(99, Math.round(lower ? 100 - p : p)))
  }

  /* Which array of a stat. Adjusted where the stat has one, garbage time in or out. */
  function column(doc, key, { adj = true, gt = false } = {}) {
    const c = doc.values[key]
    if (!c) return null
    if (adj && c.a) return gt ? (c.ag || c.a) : c.a
    return gt ? (c.rg || c.r) : c.r
  }
  const hasAdj = (doc, key) => !!(doc.values[key] && doc.values[key].a)

  const POOLS = { pos: 'position', all: 'all', hm: 'high-major', conf: 'conference', cls: 'class', age: 'age' }
  /* a class in words: one, more than one, and in front of a position ("freshman guards") */
  const CLASS = { Fr: ['freshman', 'freshmen', 'freshman'], So: ['sophomore', 'sophomores', 'sophomore'], Jr: ['junior', 'juniors', 'junior'], Sr: ['senior', 'seniors', 'senior'], Gr: ['graduate', 'graduates', 'graduate'] }
  /* cls: nothing for everybody, one class, or the page's own test for more than one (Adam, Dec 30, 2026: "select multiple grades") */
  const inClass = (p, cls) => !cls || (typeof cls === 'function' ? !!cls(p) : p[COL.cls] === cls)
  /* His age on Feb 1, or null where nobody has his birthdate. T-Rank's file, which most ages come from, fills a missing birthdate with
     October 15 of the year his class suggests, so those men are all exactly .30 past a birthday: 23 of 1,040 ages in 2017-18, 3,477 of
     4,895 in 2025-26, against about 1 in 100 in the seasons before. A stand-in says his class again, not his age, and is not shown as
     one. The few men really born that week get a rough age like everyone else without a birthday. */
  const AGE_STANDIN_FROM = '2017-18'
  const ageOf = (p, season) => (!ok(p[COL.age]) || (season >= AGE_STANDIN_FROM && Math.round(100 * p[COL.age]) % 100 === 30) ? null : p[COL.age])
  /* A rough age where his birthday isn't on file (Adam, Dec 30, 2026: "we don't need the exact birth date. Like, can we do roughly age?"):
     19 as a freshman and a year older for every year in college. The years are the most his record shows: his class, the seasons since his
     first here (`career`: his rows, {s: season, c: class}), or the class T-Rank's stand-in was made from. On 4,171 men whose birthdays we
     do have, 2021-22 to 2026-27, it is his age 53% of the time and within a year 94%; a miss by two or more is nearly always a man older
     than it says. It says his class again, so it is only ever shown, marked "about": no pool, filter or stat reads it. */
  const YEARS = ['Fr', 'So', 'Jr', 'Sr', 'Gr'], ROUGH_FRESHMAN = 19, YEARS_MOST = 7
  const roughAge = (p, season, career) => {
    if (ageOf(p, season) !== null) return null
    const y = (s) => +String(s).slice(0, 4)
    const first = (career || []).filter((r) => YEARS.includes(r.c) && r.s <= season).sort((a, b) => (a.s < b.s ? -1 : 1))[0]
    const seen = [YEARS.indexOf(p[COL.cls]), first ? YEARS.indexOf(first.c) + y(season) - y(first.s) : -1, ok(p[COL.age]) ? Math.round(p[COL.age] - 19.3) : -1]
    const most = Math.max(...seen)
    return most < 0 ? null : ROUGH_FRESHMAN + Math.min(most, YEARS_MOST)
  }
  const plural = { Guard: 'guards', Wing: 'wings', Forward: 'forwards', Center: 'centers', Big: 'bigs' } // Big: tables from before Dec 2026

  /* The qualified players a percentile is against. A pool under the floor widens, and says so. */
  function pool(doc, reg, i, name) {
    const P = doc.players, me = P[i]
    const qual = []
    for (let j = 0; j < P.length; j++) if (P[j][COL.qual]) qual.push(j)
    const f = {
      all: () => true,
      pos: (j) => P[j][COL.pos] === me[COL.pos],
      hm: (j) => reg.high_major.includes(String(P[j][COL.conf])),
      conf: (j) => P[j][COL.conf] === me[COL.conf],
      cls: (j) => P[j][COL.cls] === me[COL.cls],
      age: (j) => ok(me[COL.age]) && ok(P[j][COL.age]) && Math.abs(P[j][COL.age] - me[COL.age]) <= 0.5,
    }
    let ids = qual.filter(f[name] || f.pos)
    let used = name
    if (name === 'age' && !ok(me[COL.age])) return { ids: qual.filter(f.pos), name: 'pos', widened: 'no birthdate on file, so no same-age pool' }
    if (name === 'cls' && !CLASS[me[COL.cls]]) return { ids: qual.filter(f.pos), name: 'pos', widened: 'no class on file, so against his position' }
    if (name === 'pos' && !me[COL.pos]) return { ids: qual, name: 'all', widened: 'no position on file, so against all of D1' }
    if (ids.length < reg.min_pool) {
      const wider = name === 'pos' ? 'all' : 'pos'
      ids = qual.filter(f[wider]); used = wider
      return { ids, name: used, widened: `only ${qual.filter(f[name] || f.pos).length} players in that pool, so widened` }
    }
    return { ids, name: used, widened: null }
  }

  function poolLabel(pool_, player, { adj, season, conf }) {
    const pos = plural[player[COL.pos]] || 'players'
    const who = { pos: `D1 ${pos}`, all: 'all D1 players', hm: 'high-major players', conf: `${conf || 'conference'} players`, cls: `D1 ${(CLASS[player[COL.cls]] || ['', 'players'])[1]}`, age: 'D1 players within half a year of age' }[pool_.name]
    return `vs ${who}, ${adj ? 'opponent-adjusted' : 'raw'}, ${season}`
  }

  function valuesFor(doc, key, ids, o) {
    const c = column(doc, key, o)
    if (!c) return []
    const out = []
    for (const j of ids) if (ok(c[j])) out.push(+c[j])
    return out
  }

  /* A stat's sample, garbage time in when the toggle is on and the value moves with it. A stat that always leaves
     garbage time out (gt_side) keeps its own sample. */
  function samples(doc, stat, key, gt) {
    const moves = gt && !(stat.gt_side === 'out' && !(doc.values[stat.key] || {}).rg)
    return (moves && doc.samples[key + '_g']) || doc.samples[key]
  }

  /* The settle estimate: (n x + k prior) / (n + k). The prior is the position's mean, or for 3P%
     the fit on FT% and three-point rate (settle.py). */
  /* pull: a stat that settles at k (the player rating, 10 games) but is best read as n of it and pull of the average */
  function likely(doc, reg, stat, i, ids, o) {
    if (!stat.k || !stat.sample) return null
    /* 1.7.0: an on/off split settles by the thinner side (settle_sample), whatever its low-sample floor counts */
    const c = column(doc, stat.key, o), s = samples(doc, stat, stat.settle_sample || stat.sample, o && o.gt)
    if (!c || !s || !ok(c[i]) || !ok(s[i])) return null
    const n = +s[i]
    if (n >= stat.k) return null
    let prior
    if (stat.key === 'fg3' && reg.three_prior) {
      const ft = (doc.values.ft && doc.values.ft.r[i]), tp = (doc.values.tpar && doc.values.tpar.r[i])
      prior = 100 * (reg.three_prior[0] + reg.three_prior[1] * (ok(ft) ? ft / 100 : 0.7) + reg.three_prior[2] * (ok(tp) ? tp / 100 : 0.3))
    } else {
      const v = valuesFor(doc, stat.key, ids, o)
      prior = v.length ? v.reduce((a, b) => a + b, 0) / v.length : null
    }
    if (prior === null) return null
    const k = stat.pull || stat.k
    return (n * +c[i] + k * prior) / (n + k)
  }

  /* The player rating is this season only, so it is unsettled until he has played stat.k games (10). One test for every
     page that shows it: his games so far while it is unsettled, null once it has settled. */
  function unsettled(doc, stat, i) {
    const s = stat && stat.k && doc.samples[stat.sample]
    return s && ok(s[i]) && +s[i] < stat.k ? +s[i] : null
  }

  /* The player rating's national ranking, one rule for the page and the connector: qualified men on at least half their
     team's minutes. The rating is per possession, so without a floor a bench man can sit among the stars. 50% keeps
     every AP All-American of 2020-21 to 2025-26; 60% loses two. */
  const RATED_SHARE = 50
  function rated(doc, i, key) {
    const c = doc.values[key || 'prtg'], s = doc.values.min_share
    return !!(c && s && doc.players[i][COL.qual] && ok(c.r[i]) && ok(s.r[i]) && +s.r[i] >= RATED_SHARE)
  }
  function ratingRank(doc, i, key) {
    if (!rated(doc, i, key)) return null
    const c = doc.values[key || 'prtg'].r
    let n = 0, up = 0
    for (let j = 0; j < c.length; j++) if (rated(doc, j, key)) { n++; if (+c[j] > +c[i]) up++ }
    return { rank: up + 1, of: n }
  }

  function display(stat, v, per = 70) {
    if (!ok(v)) return null
    v = +v
    const sg = (d) => (Math.abs(v) < 0.5 * Math.pow(10, -d) ? (0).toFixed(d) : (v > 0 ? '+' : '−') + Math.abs(v).toFixed(d))
    switch (stat.unit) {
      case 'pct1': return v.toFixed(1) + '%'
      case 'per': return (v * per).toFixed(1)
      case 'num1': return v.toFixed(1)
      case 'num2': return v.toFixed(2)
      case 'sgn1': return sg(1)
      case 'ftin': return Math.floor(Math.round(v) / 12) + '′' + (Math.round(v) % 12) + '″'
      case 'lb': return Math.round(v) + ' lb'
      default: return String(v)
    }
  }

  /* 1.7.0: why a stat his season tracks has no value for him. A file written before the stat existed has no column for
     it at all; an on/off split needs play on both sides of him, and says which side is thin and by how much. Rim
     protection counts opponents' rim tries, which the file only has with him on the floor. */
  const THIN = 150          // build.py OFF_FLOOR
  function blank(doc, stat, i) {
    if (!doc.values[stat.key]) return 'comes with this season\'s next update'
    if (stat.settle_sample !== 'oo_n' || !doc.samples.off_poss) return 'no value'
    const on = doc.samples.on_poss && doc.samples.on_poss[i], off = doc.samples.off_poss[i]
    if (!ok(on) || !ok(off)) return 'no value'
    if (+on < THIN && +on <= +off) return `too little play with him on the floor (${on} possessions)`
    if (+off < THIN) return `too little play without him (${off} possessions)`
    return stat.sample === 'n_rimd' ? 'too few opponent rim tries without him to compare' : 'no value'
  }

  /* One stat for one player: everything a row on the card shows. */
  function row(doc, reg, stat, i, o) {
    const { adj = true, gt = false, per = 70 } = o || {}
    /* a stat with one pool of its own (the player rating: all of D1) keeps it, whatever pool the reader picked */
    const poolName = stat.pool || (o && o.poolName) || 'pos'
    const pl = pool(doc, reg, i, poolName)
    const v = (column(doc, stat.key, { adj, gt }) || [])[i]
    /* B114: say when a toggle cannot move this stat, instead of falling back without a word. */
    const c0 = doc.values[stat.key] || {}
    const fixed = { gt: c0.rg || stat.unit === 'ftin' || stat.unit === 'lb' ? null : (stat.gt_side || 'out'), adj: adj && !c0.a ? 'raw' : null }
    const started = doc.season >= stat.start
    if (!started || !ok(v)) return { key: stat.key, tracked: false, reason: !started ? `not tracked before ${stat.start}` : blank(doc, stat, i), pool: pl }
    /* B113/B114: a sample with garbage time in has its own column (on/off's "_g"), so the toggle
       moves the sample with the value; on/off also carries both sides, on the floor and off it. */
    const nArr = stat.sample ? samples(doc, stat, stat.sample, gt) : null
    const n = nArr ? nArr[i] : null
    const onA = doc.samples[gt && doc.samples.on_poss_g ? 'on_poss_g' : 'on_poss'], offA = doc.samples[gt && doc.samples.off_poss_g ? 'off_poss_g' : 'off_poss']
    const sides = stat.sample === 'oo_n' && onA && offA ? { on: onA[i], off: offA[i] }
      : stat.settle_sample === 'oo_n' && doc.samples.on_poss && doc.samples.off_poss ? { on: doc.samples.on_poss[i], off: doc.samples.off_poss[i] } : null
    const min = stat.floor || (stat.key.startsWith('rapm') ? reg.rapm_min : 0)
    if (min && (!ok(n) || n < min)) return { key: stat.key, tracked: true, low: true, value: +v, shown: display(stat, v, per), pool: pl, n, fixed, reason: 'low sample' }
    const refIds = min ? pl.ids.filter((j) => (nArr[j] || 0) >= min) : pl.ids
    const vals = valuesFor(doc, stat.key, refIds, { adj, gt })
    const p = pct(vals, +v, stat.lower)
    let raw = null
    if (adj && hasAdj(doc, stat.key)) raw = pct(valuesFor(doc, stat.key, refIds, { adj: false, gt }), +column(doc, stat.key, { adj: false, gt })[i], stat.lower)
    const l = likely(doc, reg, stat, i, refIds, { adj, gt })
    return { key: stat.key, tracked: true, value: +v, shown: display(stat, v, per), pct: p, raw, n, sides, fixed, poolN: vals.length, pool: pl, settling: l !== null, likely: l, likelyShown: l === null ? null : display(stat, l, per), likelyPct: l === null ? null : pct(vals, l, stat.lower) }
  }

  /* With/Without: a team's fives, summed over any men on or off. On a line by possessions, net of
     opponents' shooting luck when lg3 and lgft are given. fives rows: [ids, sec, poss, opp poss,
     pts, opp pts, opp 3PA, opp 3PM, opp FTA, opp FTM]. */
  function withWithout(fives, withIds, withoutIds) {
    const t = { sec: 0, p: 0, q: 0, pts: 0, opts: 0 }
    for (const f of fives) {
      const ids = f[0]
      if (!withIds.every((a) => ids.includes(a))) continue
      if (withoutIds.some((a) => ids.includes(a))) continue
      t.sec += f[1]; t.p += f[2]; t.q += f[3]; t.pts += f[4]; t.opts += f[5]
    }
    const ortg = t.p ? 100 * t.pts / t.p : null, drtg = t.q ? 100 * t.opts / t.q : null
    return { min: t.sec / 60, poss: t.p, ortg, drtg, net: ortg === null || drtg === null ? null : ortg - drtg }
  }

  /* B57 (Dec 2026): how much of a team's season its lineups cover. Units, pairs and With/Without come only from D1
     games whose play-by-play places all ten men (lineup_ok), garbage time out, and until Dec 2026 nothing said so:
     a team's lineups read as its season from 8 of its 31 D1 games (2024-25, 24% of its minutes; the mean 80% that
     season, 91% in 2025-26). results rows: [gid, date, opp, home, neutral, pts, opp pts, non_d1, postseason, ot,
     lineup_ok]; a D1 game is 40 minutes and 5 an overtime. */
  function coverage(T) {
    const d1 = (T.results || []).filter((g) => !g[7])
    const total = d1.reduce((a, g) => a + 40 + 5 * (g[9] || 0), 0)
    const minutes = (T.fives || []).reduce((a, f) => a + f[1], 0) / 60
    return { games: d1.filter((g) => g[10]).length, d1_games: d1.length, minutes, d1_minutes: total, share: total ? minutes / total : null }
  }

  /* Where a man fits among the five on the floor, 1 to 5, as shares of his minutes. Nobody records it, so this is an
     estimate: each five is put in order by position group (guards first, centers last), then height, weight and
     assist rate, and his place in that order is his spot. fives as in withWithout; T.roster's first column is the
     player id. A five with a man we have no row for is left out. Null when no lineup has him. */
  const DEPTH = { Guard: 0, Wing: 1, Forward: 2, Center: 3, Big: 3 }
  function spots(doc, T, id) {
    const at = new Map(doc.players.map((p, j) => [p[COL.id], j])), ast = (doc.values.ast_pct || {}).r || []
    const men = (T.roster || []).map((r) => {
      const j = at.get(r[0])
      if (j === undefined) return null
      const p = doc.players[j]
      return [DEPTH[p[COL.pos]] ?? 1, p[COL.ht] || 77, p[COL.wt] || 200, -(ast[j] || 0), +r[0]]
    })
    const me = (T.roster || []).findIndex((r) => r[0] === id), sec = [0, 0, 0, 0, 0]
    for (const f of T.fives || []) {
      if (!f[0].includes(me) || f[0].length !== 5 || f[0].some((k) => !men[k])) continue
      const order = f[0].slice().sort((a, b) => { for (let k = 0; k < 5; k++) if (men[a][k] !== men[b][k]) return men[a][k] - men[b][k]; return 0 })
      sec[order.indexOf(me)] += f[1]
    }
    const total = sec.reduce((a, b) => a + b, 0)
    return total ? { minutes: total / 60, shares: sec.map((s) => s / total) } : null
  }

  const nth = (n) => { const v = n % 100; return n + (['th', 'st', 'nd', 'rd'][(v - 20) % 10] || ['th', 'st', 'nd', 'rd'][v] || 'th') }

  /* Part 2. The possession-weighted strength of the defenses he played, as a rank in his position. */
  function schedule(doc, i) {
    const c = doc.values.def_faced && doc.values.def_faced.r, P = doc.players
    if (!c || !ok(c[i])) return null
    const pos = P[i][COL.pos]
    const vals = []
    for (let j = 0; j < P.length; j++) if (P[j][COL.qual] && P[j][COL.pos] === pos && ok(c[j])) vals.push(+c[j])
    if (!P[i][COL.qual] || !vals.length) return { rank: null, of: vals.length, value: +c[i], text: `Defenses faced allowed ${(+c[i]).toFixed(1)} points per 100` }
    const rank = 1 + vals.filter((v) => v < +c[i]).length
    const who = `among D1 ${plural[pos] || 'players'}`
    return { rank, of: vals.length, value: +c[i], text: `Faced the ${rank === 1 ? '' : nth(rank) + '-'}toughest schedule ${who}` }
  }

  /* Part 2. How sure the opponent adjustment is: measured by confidence.py. */
  function confidence(doc, i) {
    const v = (doc.adjconf || [])[i]
    if (!ok(v)) return null
    const games = doc.players[i][COL.gp], links = (doc.links || {})[String(doc.players[i][COL.conf])] ?? null
    const label = v >= 80 ? 'Firm' : v >= 50 ? 'Firming' : 'Early'
    return { score: v, label, games, links, text: `${label}: ${games} game${games === 1 ? '' : 's'}, ${links === null ? 'no' : links.toFixed(1)} non-conference D1 games per conference team` }
  }

  /* Team ranks (1.5.0): a D1 rank for every team stat, the page and the connector from this one rule.
     Rank = 1 + the number of D1 teams that season with a better value, so equal values share a place;
     "of N" counts the teams with one. dir: high (1st is the highest, which is best), low (1st is the
     lowest, which is best), most (1st is the most: style and luck, not quality). sos is the average net
     rating of the D1 opponents faced, so 1st is the hardest schedule. oorb, opponents' offensive rebound
     rate, is 100 minus this team's defensive rebound rate, as the Defense row shows it. */
  const TEAM_RANKS = { net: 'high', adjo: 'high', adjd: 'low', tempo: 'most', market: 'high', bpi: 'high', sos: 'high', luck: 'most',
    efg: 'high', tov: 'low', orb: 'high', ftr: 'high', oefg: 'low', otov: 'high', oorb: 'low', oftr: 'low',
    rim: 'most', mid: 'most', three: 'most', orim: 'most', omid: 'most', othree: 'most' }
  const RANK_WORD = { sos: 'hardest', tempo: 'fastest', luck: 'luckiest' }
  const teamStat = (r, k) => (k === 'oorb' ? (ok(r.drb) ? Math.round(10 * (100 - r.drb)) / 10 : null) : ok(r[k]) ? +r[k] : null)
  function teamRank(tb, r, k) {
    const dir = TEAM_RANKS[k], v = teamStat(r, k)
    const vals = tb.teams.map((x) => teamStat(x, k)).filter((x) => x !== null)
    const word = RANK_WORD[k] || (dir === 'most' ? 'most' : '')
    if (v === null) return { key: k, value: null, rank: null, of: vals.length, dir, word }
    return { key: k, value: v, rank: 1 + vals.filter((x) => (dir === 'low' ? x < v : x > v)).length, of: vals.length, dir, word }
  }
  const teamRanks = (tb, r) => Object.fromEntries(Object.keys(TEAM_RANKS).map((k) => [k, teamRank(tb, r, k)]))

  /* Savant value's rank on a roster (1.5.0): among the qualified players at his position that
     season, all of D1, 1 + the number with more value. Everyone has a value; only a qualified
     player has a rank, as only he has a percentile. */
  const POS_WORD = plural
  function valueRank(doc, i) {
    const c = doc.values.value && doc.values.value.r, P = doc.players
    if (!c || !ok(c[i])) return null
    const pos = P[i][COL.pos], v = +c[i], vals = []
    for (let j = 0; j < P.length; j++) if (P[j][COL.qual] && P[j][COL.pos] === pos && ok(c[j])) vals.push(+c[j])
    const pool = POS_WORD[pos] || String(pos || '').toLowerCase()
    if (!P[i][COL.qual]) return { value: v, rank: null, of: vals.length, pool, qualified: false }
    return { value: v, rank: 1 + vals.filter((x) => x > v).length, of: vals.length, pool, qualified: true }
  }

  /* A lineup's names (1.5.0): surnames, with a first initial where two in the same unit share one
     ("A. Boozer, C. Boozer"), and the whole first name where the initials match too (Duke 2025-26 has
     Cameron and Cayden Boozer: "Cameron Boozer, Cayden Boozer"). */
  function unitNames(names) {
    const last = names.map(surname), first = names.map((n) => String(n || '').trim().split(/\s+/)[0] || '')
    const key = (i) => last[i].toLowerCase(), count = (f) => { const c = {}; names.forEach((_, i) => { const k = f(i); c[k] = (c[k] || 0) + 1 }); return c }
    const bySur = count(key), byIni = count((i) => `${key(i)}|${(first[i][0] || '').toLowerCase()}`)
    return names.map((n, i) => {
      if (bySur[key(i)] < 2 || !first[i] || first[i] === last[i]) return last[i]
      return byIni[`${key(i)}|${(first[i][0] || '').toLowerCase()}`] < 2 ? `${first[i][0]}. ${last[i]}` : `${first[i]} ${last[i]}`
    })
  }

  /* Part 3. value = (rate - replacement) × possessions ÷ 100, from the stored rate. */
  function valueLine(doc, i) {
    const v = doc.values.value && doc.values.value.r[i]
    if (!ok(v)) return null
    const vp = doc.vparts || {}, pos = doc.players[i][COL.pos], poss = doc.samples.poss[i]
    const parts = {}
    for (const k of ['scoring', 'playmaking', 'rebounding', 'defense', 'floor']) parts[k] = vp[k] ? vp[k][i] : null
    return { value: +v, rate: vp.rate ? vp.rate[i] : null, replacement: (doc.repl || {})[pos] ?? null, possessions: poss, parts, on_floor_part: doc.season >= '2024-25' }
  }
  /* Savant value (Adam, Dec 28, 2026: "the all American teams replacement with no bias or voting"): how good a man has been times how
     much he has played. How good is his player rating with the recruiting stars taken out: they help call next season, and a
     high school ranking is no part of what he has done in this one. Times his possessions, it is the points his team is better
     off for having had him out there and not an average D1 man.
     A blowout doesn't count against him (Adam, Dec 27, 2026): stars sit once a game is decided, most of all on good teams. A game
     decided by 15 or more counts at the share of a game he plays in his closer ones, in every season, and a game left out of the
     table because the other team's box score is broken is back in (Zion Williamson was short two, Dec 30, 2026). Both are worked out in
     pipeline/college/full_games.py: doc.full.poss is what each man's season counts for, and doc.full.back[i] is [games, possessions,
     rating points] the lost games gave him. A table built before that has the lineups' version, from 2024-25, or none. */
  function seasonValue(doc) {
    const c = doc.values.prtg && doc.values.prtg.r, stars = (doc.rparts || {}).recruiting || [], S = doc.samples, poss = S.poss_g || S.poss, F = doc.full
    if (!c) return null
    const share = (on, off, i) => (on && off && ok(on[i]) && ok(off[i]) && on[i] > 0 ? on[i] / (on[i] + off[i]) : null)
    return doc.players.map((p, i) => {
      if (!ok(c[i]) || !ok(poss[i])) return null
      const [games, more, better] = (F && F.back[i]) || [0, 0, 0], live = share(S.on_poss, S.off_poss, i), all = share(S.on_poss_g, S.off_poss_g, i)
      const full = F ? F.poss[i] : Math.round(live === null || all === null ? poss[i] : poss[i] * live / all), rate = Math.round(100 * (c[i] - (stars[i] || 0) + better)) / 100
      return { rate, gp: p[COL.gp] + games, poss: poss[i] + more, full, total: Math.round(rate * full / 10) / 10 }
    })
  }
  /* The best seasons in D1 on one list, any position. Ties go by id, so the list never depends on the file's order. */
  function topSeasons(doc, n = 20) {
    const V = seasonValue(doc), P = doc.players
    if (!V) return null
    const rows = P.map((_, i) => i).filter((i) => P[i][COL.qual] && V[i]).map((i) => ({ i, rating: doc.values.prtg.r[i], ...V[i] }))
    rows.sort((a, b) => b.total - a.total || (String(P[a.i][COL.id]) < String(P[b.i][COL.id]) ? -1 : 1))
    rows.forEach((r, k) => { r.rank = k && rows[k - 1].total === r.total ? rows[k - 1].rank : k + 1 })
    return { of: rows.length, rows: rows.slice(0, n) }
  }
  /* Tables built before Dec 28, 2026 store the older Savant value (box score over a replacement at his position). Everything that
     reads a season's table puts the number above in its place with this, so the page, the homepage, the Lab and the Data Room
     can't disagree. A table that says value_basis is left alone. */
  function withSeasonValue(doc) {
    const V = doc.value_basis ? null : seasonValue(doc)
    if (V) { doc.values.value = { r: V.map((x) => x && x.total) }; doc.value_basis = 'rating' }
    return doc
  }
  /* And its words, for whatever reads the registry: a published registry still describes the older number. It has no settle point:
     it is a running total, not a rate that closes in on something. */
  const VALUE_WORDS = {
    what: 'Points added this season over an average D1 player: how good he has been times how much he has played. Missed games cost value. The Savant value list is ranked on it, with no votes and no recruiting stars in it. The model’s view, not a verdict.',
    formula: '(Player rating - its recruiting part) × possessions ÷ 100. A game decided by 15 or more counts at the share of a game he plays in closer ones',
    k: null, settle_sample: null,
  }
  const PTS_WORDS = {
    what: 'What he scores in 70 of his team’s possessions, about one college game. So a man who plays 20 minutes and one who plays 35 are compared as if both played it all.',
    formula: 'Points ÷ his team’s possessions while he is on the floor × 70 (or 100)',
  }
  function withValueWords(reg) {
    const s = reg.stats.find((x) => x.key === 'value')
    if (s && /replacement/.test(s.what)) Object.assign(s, VALUE_WORDS)
    /* "The player's possessions" read as the ones he finished himself (Adam, Dec 29, 2026). They are all of his team's while he is out there. */
    const p = reg.stats.find((x) => x.key === 'pts')
    if (p && p.formula === "Points ÷ the player's possessions") Object.assign(p, PTS_WORDS)
    return reg
  }
  /* Savant value against his own position (Adam, Dec 29, 2026: "compared to their own position, kind of like how All Savant was, but
     with a better metric"). Savant value's zero is the average D1 man, whoever he is, so a center starts ahead of a wing. Here the
     zero is the average D1 man at his own position: every man's rate there, weighed by the possessions he played, which is how the
     rating's own zero is set. */
  function positionAverages(doc) {
    const V = seasonValue(doc), sum = {}
    if (!V) return null
    doc.players.forEach((p, i) => { if (V[i] && p[COL.pos]) { const a = sum[p[COL.pos]] || (sum[p[COL.pos]] = [0, 0]); a[0] += V[i].rate * V[i].poss; a[1] += V[i].poss } })
    return Object.fromEntries(Object.entries(sum).filter(([, a]) => a[1] > 0).map(([k, a]) => [k, Math.round(100 * a[0] / a[1]) / 100]))
  }
  /* Everyone qualified, best first: rank among all of them, posRank among the men at his position. */
  function positionSeasons(doc) {
    const V = seasonValue(doc), zero = positionAverages(doc), P = doc.players
    if (!V) return null
    const rows = P.map((_, i) => i).filter((i) => P[i][COL.qual] && V[i] && zero[P[i][COL.pos]] !== undefined)
      .map((i) => { const z = zero[P[i][COL.pos]]; return { i, pos: P[i][COL.pos], zero: z, rating: doc.values.prtg.r[i], ...V[i], total: Math.round((V[i].rate - z) * V[i].full / 10) / 10 } })
    rows.sort((a, b) => b.total - a.total || (String(P[a.i][COL.id]) < String(P[b.i][COL.id]) ? -1 : 1))
    const seen = {}
    rows.forEach((r, k) => {
      r.rank = k && rows[k - 1].total === r.total ? rows[k - 1].rank : k + 1
      const s = seen[r.pos] || (seen[r.pos] = { n: 0, last: null })
      s.n++; r.posRank = s.last && s.last.total === r.total ? s.last.posRank : s.n; s.last = r
    })
    return { of: rows.length, zero, posOf: Object.fromEntries(Object.entries(seen).map(([k, s]) => [k, s.n])), rows }
  }
  /* The All-Savant teams, from that number and no votes: two guards, two wings or forwards and a center. A man makes one national
     team. A league with nobody at a position gives the seat to its next best man, and the seat says so. (They were called our
     All-Americans for part of Dec 29, 2026, which is where the function's name comes from.) */
  const SHAPE = [[['Guard'], 2], [['Wing', 'Forward'], 2], [['Center'], 1]]
  function allAmericans(doc) {
    const T = positionSeasons(doc), P = doc.players
    if (!T) return null
    /* everybody at his own position first; only then does an empty seat go to the best man left, so a guard's seat never takes the best wing */
    const five = (pool, used, fill) => {
      const mine = new Set(), seats = SHAPE.map(() => []), next = (fits) => { const r = pool.find((x) => !mine.has(x.i) && !used.has(x.i) && fits(x)); if (r) mine.add(r.i); return r }
      SHAPE.forEach(([pos, n], k) => { for (let r; seats[k].length < n && (r = next((x) => pos.includes(x.pos)));) seats[k].push(r) })
      if (fill) SHAPE.forEach(([pos, n], k) => { for (let r; seats[k].length < n && (r = next(() => true));) seats[k].push({ ...r, filled: pos.join(' or ') }) })
      return seats.flat()
    }
    const used = new Set(), none = new Set(), national = [1, 2, 3].map(() => { const t = five(T.rows, used); t.forEach((r) => used.add(r.i)); return t }), conference = {}
    for (const c of new Set(T.rows.map((r) => P[r.i][COL.conf]).filter(Boolean))) conference[c] = five(T.rows.filter((r) => P[r.i][COL.conf] === c), none, true)
    /* The teams of one conference, one class, or both at once (Adam, Dec 29, 2026: "conference and age"). A second or third team
       only where there are men left to seat all five at their own positions; the first takes whoever there is. */
    const cut = (conf, cls) => {
      const rows = T.rows.filter((r) => (!conf || String(P[r.i][COL.conf]) === String(conf)) && inClass(P[r.i], cls)), taken = new Set(), out = []
      for (let k = 0; k < 3; k++) {
        const t = five(rows, taken, true)
        if (!t.length || (k && (t.length < 5 || t.some((r) => r.filled)))) break
        t.forEach((r) => taken.add(r.i)); out.push(t)
      }
      return out
    }
    return { national, conference, freshman: five(T.rows.filter((r) => P[r.i][COL.cls] === 'Fr'), none), cut, zero: T.zero, posOf: T.posOf }
  }
  /* The All-Savant Player of the Year: the most Savant value in the country, whatever his position, or the most in one conference or
     class. The teams count from a man's own position because each seat is for a position; this award isn't. One winner (Adam,
     Dec 30, 2026: "We can’t be having co winners every year jeez"). When others are within POY_CLOSE of the top total, a gap far inside
     what the number can tell apart, it goes to whoever of them was better per possession (rate). Only a near-perfect tie is
     shared: a man that close whose total is less than POY_TIE points from the winner's. One rule for every season, conference and class.
     Returns the winner's row of topSeasons with close, the men within POY_CLOSE (null when nobody else is), and shared, everyone who gets the
     award (just him, unless it is a tie), both best total first. Null when nobody is ranked. */
  const POY_CLOSE = 0.03, POY_TIE = 1
  function playerOfYear(doc, conf, cls) {
    const T = topSeasons(doc, Infinity), P = doc.players, L = T ? T.rows.filter((r) => (!conf || String(P[r.i][COL.conf]) === String(conf)) && inClass(P[r.i], cls)) : []
    if (!L.length) return null
    const close = L.filter((r, k) => !k || (L[0].total > 0 && r.total >= L[0].total * (1 - POY_CLOSE)))
    const w = close.reduce((a, r) => (r.rate > a.rate ? r : a)), tenths = (x) => Math.round(x * 10)
    return { ...w, close: close.length > 1 ? close : null, shared: close.filter((r) => Math.abs(tenths(r.total) - tenths(w.total)) < tenths(POY_TIE)) }
  }
  /* Where a player stands on the lists that rank players: his player rating, Savant value, and Savant value at his own position. A
     part is null when that list does not rank him. Returns a function of his row, so each order is worked out once. */
  function places(doc) {
    const T = topSeasons(doc, Infinity), top = new Map((T ? T.rows : []).map((r) => [r.i, r]))
    const Q = positionSeasons(doc), pos = new Map((Q ? Q.rows : []).map((r) => [r.i, r]))
    return (i) => ({ rating: ratingRank(doc, i), top: top.has(i) ? { ...top.get(i), of: T.of } : null, pos: pos.has(i) ? { ...pos.get(i), of: Q.posOf[pos.get(i).pos] } : null })
  }
  /* The betting market beside our own rating, put on every team's row: where we have it, where the market has it, and gap, how many
     places higher we are. Places, not points: the market's ratings are pulled toward the middle (their spread is about four fifths of
     ours), so in points we would be "higher" on nearly every good team. Among the teams with closing lines; null for the rest. */
  function withMarketGap(tb) {
    const L = tb.teams.filter((r) => ok(r.market) && ok(r.net)), at = (k) => { const first = new Map(); L.map((r) => +r[k]).sort((a, b) => b - a).forEach((x, i) => { if (!first.has(x)) first.set(x, i + 1) }); return first }
    const ours = at('net'), theirs = at('market')
    for (const r of tb.teams) { const on = ok(r.market) && ok(r.net); r.us_rank = on ? ours.get(+r.net) : null; r.market_rank = on ? theirs.get(+r.market) : null; r.gap = on ? r.market_rank - r.us_rank : null }
    return tb
  }
  /* How far along its slider a rank sits: 1st at the right end (1), 10th two thirds of the way, 1,000th and beyond at the left (0).
     Even steps would put every good player in the last hair of the track. */
  const slide = (rank) => Math.max(0, 1 - Math.log10(rank) / 3)
  /* How far luck alone can move an on/off, in points per 100 possessions, 9 times in 10. One possession is worth 1.09 points give or
     take 1.17 (759,390 of them in 2025-26), and the difference is made of four averages: ours and theirs, with him on and off. The side
     he plays less decides it, which is why the best players' numbers jump around most: their coaches hardly sit them. Resampling whole
     games of 919 players gives the same width (166.8 against the 165.5 here). It is wide even over a full season, about 12 points. */
  const POSS_SD = 1.17
  const onOffMargin = (on, off) => (on > 0 && off > 0 ? 1.645 * 100 * POSS_SD * Math.sqrt(2 / on + 2 / off) : null)
  /* ---- one game against his usual, and the cuts of his game log. A game here is { min, pts, fgm, fga, m3, a3, ftm, fta, reb, ast, tov,
     stl, blk, pfl, counts, ... }; counts: against a D1 team, with both teams' box scores and his minutes on file. Those are the games every
     rate on the site is built from. ---- */
  const LOG_STATS = [['min', 'Minutes', 'context'], ['pts', 'Points'], ['ts', 'True shooting %'], ['reb', 'Rebounds'], ['ast', 'Assists'], ['tov', 'Turnovers', 'low'], ['stl', 'Steals'], ['blk', 'Blocks'], ['pfl', 'Fouls', 'low']]
  const MIN_USUAL = 3
  const add = (games, k) => games.reduce((a, g) => a + (g[k] || 0), 0)
  const tsOf = (games) => { const n = add(games, 'fga') + 0.475 * add(games, 'fta'); return n ? 100 * add(games, 'pts') / (2 * n) : null }
  /* His usual is the average of his other games this season, so a big night is not measured against itself. z: how far from it, in his
     own game-to-game swings, for the length of a bar and nothing else. Null with fewer than 3 other games. */
  function against(games, g) {
    const o = games.filter((x) => x !== g && x.counts)
    if (o.length < MIN_USUAL) return null
    return LOG_STATS.map(([key, label, kind]) => {
      const ts = key === 'ts', v = ts ? tsOf([g]) : g[key], usual = ts ? tsOf(o) : add(o, key) / o.length
      const each = ts ? o.map((x) => tsOf([x])).filter(ok) : o.map((x) => x[key]), m = each.reduce((a, b) => a + b, 0) / (each.length || 1)
      const sd = Math.max(ts ? 10 : 0.75, Math.sqrt(each.reduce((a, b) => a + (b - m) ** 2, 0) / (each.length || 1)))
      return { key, label, kind: kind || 'high', v, usual, diff: ok(v) && ok(usual) ? v - usual : null, z: ok(v) && ok(usual) ? (v - usual) / sd : null, games: o.length }
    })
  }
  /* Everything the game log can say about one night, against his other games: what against() has and the rest. [key, name, kind, group, how it
     is worked out over a set of games, the least a usual swing can be]. tp and tm are his team's shots, trips to the line and turnovers and its minutes that night. */
  const share = (a, b, k = 1) => (b ? 100 * k * a / b : null), mean = (k) => (L) => add(L, k) / L.length, p40 = (k) => (L) => { const m = add(L, 'min'); return m ? 40 * add(L, k) / m : null }
  const NIGHT = [['score', 'Game score', 'high', 'top', mean('score'), 1.5], ['pts', 'Points', 'high', 'box', mean('pts'), 0.75], ['reb', 'Rebounds', 'high', 'box', mean('reb'), 0.75], ['ast', 'Assists', 'high', 'box', mean('ast'), 0.75], ['stl', 'Steals', 'high', 'box', mean('stl'), 0.75], ['blk', 'Blocks', 'high', 'box', mean('blk'), 0.75], ['tov', 'Turnovers', 'low', 'box', mean('tov'), 0.75], ['pfl', 'Fouls', 'low', 'box', mean('pfl'), 0.75],
    ['ts', 'True shooting %', 'high', 'shot', tsOf, 10], ['efg', 'Effective FG%', 'high', 'shot', (L) => share(add(L, 'fgm') + 0.5 * add(L, 'm3'), add(L, 'fga')), 10], ['fg2', '2-point %', 'high', 'shot', (L) => share(add(L, 'fgm') - add(L, 'm3'), add(L, 'fga') - add(L, 'a3')), 12], ['fg3', '3-point %', 'high', 'shot', (L) => share(add(L, 'm3'), add(L, 'a3')), 15], ['ft', 'Free throw %', 'high', 'shot', (L) => share(add(L, 'ftm'), add(L, 'fta')), 12],
    ['min', 'Minutes', 'context', 'role', mean('min'), 2], ['fga', 'Shots taken', 'context', 'role', mean('fga'), 1], ['a3', 'Threes taken', 'context', 'role', mean('a3'), 0.75], ['fta', 'Free throws taken', 'context', 'role', mean('fta'), 0.75], ['usg', 'Usage %', 'context', 'role', (L) => { const n = L.reduce((a, g) => a + (g.tm ? g.min * 5 * g.tp / g.tm : 0), 0); return n ? 100 * (add(L, 'fga') + 0.44 * add(L, 'fta') + add(L, 'tov')) / n : null }, 3],
    ['pts40', 'Points', 'high', 'per', p40('pts'), 2], ['reb40', 'Rebounds', 'high', 'per', p40('reb'), 1.5], ['ast40', 'Assists', 'high', 'per', p40('ast'), 1], ['tov40', 'Turnovers', 'low', 'per', p40('tov'), 1]]
  /* place: where this night is among his games that count, 1 the best (the fewest, for turnovers and fouls). A game he has no such number for is not in it. */
  function night(games, g) {
    const o = games.filter((x) => x !== g && x.counts && x.min > 0)
    if (o.length < MIN_USUAL || !(g.min > 0)) return null
    return NIGHT.map(([key, label, kind, group, f, least]) => {
      const L = key === 'score' ? o.filter((x) => ok(x.score)) : o
      if (key === 'score' && (!ok(g.score) || L.length < MIN_USUAL)) return null
      const v = f([g]), usual = f(L), each = L.map((x) => f([x])).filter(ok), m = each.reduce((a, b) => a + b, 0) / (each.length || 1)
      const sd = Math.max(least, Math.sqrt(each.reduce((a, b) => a + (b - m) ** 2, 0) / (each.length || 1))), both = ok(v) && ok(usual)
      return { key, label, kind, group, v, usual, diff: both ? v - usual : null, z: both ? (v - usual) / sd : null, place: both ? 1 + each.filter((x) => (kind === 'low' ? x < v : x > v)).length : null, of: each.length + 1, games: L.length }
    }).filter(Boolean)
  }
  /* One number for every man's every game of a team: the game score of pipeline/college/next_refresh.py scores(), from the team's own box
     and the game's possessions, which take both teams' boxes and come from the pipeline (R.poss). R is wild-<season>.json's rate, teams the season's team table, D the team's file.
     Returns {game: {player: score}}; a game whose box does not add up to the score, or against a team outside D1, is left out. */
  function gameScores(R, teams, D) {
    const T = {}, P = R.poss || {}; let gp = 0, o = 0, d = 0
    for (const t of teams) { T[t.id] = t; gp += t.gp; o += t.adjo * t.gp; d += t.adjd * t.gp }
    o /= gp; d /= gp
    const by = {}, out = {}, me = T[D.team]
    for (const i of Object.keys(D.log)) for (const x of D.log[i]) (by[x[0]] ||= []).push([String(D.roster[i][0]), x])
    for (const gid of Object.keys(by)) {
      const L = by[gid], x0 = L[0][1], opp = T[x0[2]], sum = (k) => L.reduce((a, [, x]) => a + (x[k] || 0), 0)
      const pts = sum(8), fga = sum(10), fta = sum(14), tov = sum(17), min = L.reduce((a, [, x]) => a + (x[7] > 0 ? x[7] : 0), 0)
      if (!me || !opp || x0[22] || !P[gid] || pts !== x0[5] || !min) continue
      const poss = P[gid], used = fga + 0.44 * fta + tov, site = x0[4] ? 0 : x0[3] ? 1 : -1
      out[gid] = {}
      for (const [id, x] of L) {
        if (!(x[7] > 0)) continue
        const m = { pts: x[8], fgm: x[9], fga: x[10], fta: x[14], reb: x[15], ast: x[16], tov: x[17], stl: x[18], blk: x[19], pf: x[20] }, on = x[7] * 5 / min * poss
        let v = 0
        for (const k of Object.keys(R.value)) v += R.value[k] * (m[k] - on * R.avg[k])
        out[gid][id] = v - (opp.adjd - d) / 100 * poss * (m.fga + 0.44 * m.fta + m.tov) / used + R.oO * (opp.adjo - o) / 100 * on / 5 + R.site * site * on / poss / 5
      }
    }
    return out
  }
  /* One row of a split: his box score over those games, for every 40 minutes. The log has no possessions, so no per-70 here. */
  function logRow(name, games) {
    const min = add(games, 'min'), fga = add(games, 'fga'), a3 = add(games, 'a3'), plays = fga + 0.475 * add(games, 'fta') + add(games, 'tov'), per = (k) => (min ? 40 * add(games, k) / min : null)
    return { name, g: games.length, min, pts: per('pts'), ts: tsOf(games), efg: fga ? 100 * (add(games, 'fgm') + 0.5 * add(games, 'm3')) / fga : null, fg3: a3 ? 100 * add(games, 'm3') / a3 : null, ast: per('ast'), reb: per('reb'), tov: plays ? 100 * add(games, 'tov') / plays : null }
  }
  /* Every way the page cuts the log itself. A game also carries: pf and pa (the score), start (1 when he started), days (since his team's
     last game, null for its first) and dfn (the opponent's place on adjusted defense). Each cut is [name, rows]; one with a single row is dropped. */
  function logSplits(all) {
    const L = all.filter((g) => g.counts), by = (rows) => rows.map(([n, f]) => logRow(n, L.filter(f))).filter((r) => r.g)
    const cut = {
      result: by([['Wins', (g) => g.pf > g.pa], ['Losses', (g) => g.pf < g.pa]]),
      margin: by([['Decided by 5 or less', (g) => Math.abs(g.pf - g.pa) <= 5], ['By 6 to 15', (g) => Math.abs(g.pf - g.pa) > 5 && Math.abs(g.pf - g.pa) <= 15], ['By 16 or more', (g) => Math.abs(g.pf - g.pa) > 15]]),
      dfn: by([['Top 50 defenses', (g) => ok(g.dfn) && g.dfn <= 50], ['51st to 150th', (g) => ok(g.dfn) && g.dfn > 50 && g.dfn <= 150], ['151st or lower', (g) => ok(g.dfn) && g.dfn > 150]]),
      form: [5, 10].filter((n) => L.length > n).map((n) => logRow(`Last ${n} games`, L.slice(-n))),
      rest: by([['Played the day before', (g) => ok(g.days) && g.days <= 1], ['1 or 2 days off', (g) => ok(g.days) && g.days > 1 && g.days <= 3], ['3 to 5 days off', (g) => ok(g.days) && g.days > 3 && g.days <= 6], ['6 or more days off', (g) => ok(g.days) && g.days > 6]]),
      start: by([['Started', (g) => g.start], ['Off the bench', (g) => !g.start]]),
    }
    for (const k of Object.keys(cut)) if (cut[k].length < (k === 'form' ? 1 : 2)) delete cut[k]; else cut[k].push(logRow('All his games', L))
    return cut
  }
  /* One season of a man's Career tab as one short row: his player rating and its place in the country, his Savant value and its place, games so
     far if still settling, his All-Savant team (1 to 3, or 0), his shots by zone (rim, paint, mid-range, three) and the parts of his rating.
     The site's build writes these for everybody (scripts/lib/cbb-careers.mjs), so the tab doesn't need each season's whole file; without
     them the page makes the same rows here from those files. doc is a season already through withSeasonValue, stat the registry's prtg. */
  const PARTS = ['scoring', 'playmaking', 'rebounding', 'stocks', 'team', 'minutes', 'recruiting', 'position', 'lineups']
  function careerRows(doc, stat) {
    const V = doc.values, at = places(doc), AA = allAmericans(doc), team = new Map(), zone = (k, i) => (doc.samples[k] || [])[i] || 0
    if (AA) AA.national.forEach((five, k) => five.forEach((r) => team.set(r.i, k + 1)))
    return (i) => {
      const x = at(i), z = [zone('n_rim', i), zone('n_pnt', i), zone('n_mid', i), zone('n_c3', i) + zone('n_ab3', i)], num = (v) => (ok(v) ? v : null)
      return [V.prtg ? num(V.prtg.r[i]) : null, x.rating ? x.rating.rank : 0, V.value && V.prtg ? num(V.value.r[i]) : null, x.top ? x.top.rank : 0, V.prtg ? unsettled(doc, stat, i) : null, team.get(i) || 0,
        zone('n_fg', i) && z.some((n) => n) ? z : 0, doc.rparts ? PARTS.map((k) => (doc.rparts[k] ? num(doc.rparts[k][i]) : null)) : 0]
    }
  }
  const recompute = (l) => (l.rate - l.replacement) * (l.possessions || 0) / 100

  return { careerRows, PARTS, seasonValue, withSeasonValue, withValueWords, topSeasons, positionAverages, positionSeasons, allAmericans, POY_CLOSE, POY_TIE, playerOfYear, against, logSplits, logRow, night, gameScores, LOG_STATS, onOffMargin, ageOf, roughAge, CLASS, places, withMarketGap, slide, schedule, confidence, valueLine, recompute, surname, unitNames, TEAM_RANKS, teamRank, teamRanks, valueRank, POS_WORD, COL, ok, pct, column, hasAdj, POOLS, pool, poolLabel, valuesFor, samples, likely, unsettled, RATED_SHARE, rated, ratingRank, display, row, withWithout, coverage, spots }
})
