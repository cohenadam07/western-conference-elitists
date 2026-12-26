// A second calculation of what every player would be worth on a new deal, one player at a time and in another language than
// pipeline/basketball/contract_value/forecast.py, from the same cards and the same learned numbers (forecast_model.json).
// check.mjs compares the two, for every player. Savant value's rate comes from the page's own savant-value.js.

// stat: [where it is on the card, what counts as its evidence, a season back counts, evidence worth as much as the average]
export const LOOK = {
  ts: ['ts', 'own', 0.5, 266], sh3: ['tp3', 'own', 0.95, 41], sh2: ['tp2', 'own', 0.55, 213], ft: ['ft', 'own', 0.55, 40],
  a3: ['tp3a', 'poss', 0.25, 437], fta: ['fta', 'poss', 0.15, 109], tsa: [(c) => c.shots, 'poss', 0.25, 219], usg: ['usg', 'poss', 0.25, 219],
  ast: ['ast', 'poss', 0.45, 437], tov75: ['tov75', 'poss', 0.45, 665], oreb: ['oreb', 'poss', 0.45, 1094], dreb: ['dreb', 'poss', 0.5, 656],
  stl: ['stl', 'poss', 0.7, 1094], blk: ['blk', 'poss', 0.55, 437], onoff: ['onoffadj', 'both', 0.65, 1112],
  mpg: [(c) => (c.gp ? c.min / c.gp : null), 'gp', 0.2, 11], rt: [(c) => c.rate, 'poss', 0.45, 1108],
  bp: [(c) => (c.of('bpm') == null ? null : Math.min(18, Math.max(-15, c.of('bpm')))), 'poss', 0.35, 443],
}
// for how good he will be: how much of what sets a man apart in a stat is his for good, how much of the rest lasts from one season to the next, and the
// sample at which luck still counts as much as he does
export const TRUST = {
  ts: [0.445, 0.753, 184], sh3: [0.707, 0.783, 144], sh2: [0.364, 0.803, 178], ft: [0.5, 0.899, 41.5], a3: [0.192, 0.85, 253], fta: [0.097, 0.887, 45.5],
  tsa: [0.403, 0.888, 146], usg: [0.401, 0.897, 152], ast: [0.5, 0.87, 322], tov75: [0.146, 0.936, 839], oreb: [0.074, 0.893, 969], dreb: [0.675, 0.789, 686],
  stl: [0.621, 0.896, 974], blk: [0.534, 0.669, 224], onoff: [0, 0.868, 815], rt: [0.108, 0.895, 620], bp: [0.125, 0.892, 462],
}
// how much the trees count for, each season ahead: less further out, where fewer past seasons are in to learn from
export const TREES_COUNT = [0.33, 0.29, 0.25, 0.2, 0.16]
// no RAPM on file: what young players with his BPM and on/off had, offense then defense
const NO_RAPM = [[-0.262, 0.401, 0.237], [0.022, 0.07, 0.195]]
// the RAPM a man with his BPM usually has, and the possessions that move a RAPM half way there from zero
const USUAL_RAPM = [[-0.137, 0.513], [0.018, 0.131]], HALF_WAY = [8820, 13450]
const GAMES = { 1998: 50, 2011: 66, 2019: 72, 2020: 72 }
const label = (y) => `${y}-${String((y + 1) % 100).padStart(2, '0')}`
const WHY = ['heals', 'lasts', 'nags', 'sat']
const above = (v, t) => Math.max(v - t, 0)

/* Every card since 1996-97 by player and year. `players(season)` gives a season's rows, `values(rows)` its Savant values, `deeper(season)` the deeper
   file ("x_" stats) and `every` the stats on file that are read over a whole career: {stat: possessions, shots or games the average counts for}. */
export function history({ players, values, posOf, last, live, missed, rapm, playoffs, deeper, every = {} }) {
  const by = new Map(), tall = {}, means = {}, names = Object.keys(every), middle = {}
  for (let y = 1996; y <= last; y++) {
    const rows = players(label(y)), value = values(rows), deep = (names.length && deeper?.(label(y))) || { keys: [], players: {} }, place = Object.fromEntries(deep.keys.map((k, i) => [`x_${k}`, i]))
    for (const p of rows) {
      const v = value.get(p.id)
      if (!v) continue
      const cell = (k) => p.m?.[k]?.season || {}, of = (k) => cell(k).v ?? null
      const c = { y, p, pos: posOf(p), of, rate: v.rate, poss: cell('pts').n || 0, min: cell('onoffadj').n || cell('minshare').n || 0, gp: cell('avail').n || 0, own: (k) => cell(k).n || 0 }
      c.games = y === live && of('avail') ? Math.max(Math.round((100 * c.gp) / of('avail')), c.gp, 1) : GAMES[y] || 82
      c.shots = of('ts') && of('pts') != null ? (of('pts') * 100) / 75 / (2 * of('ts')) : 0
      const off = c.min && of('minshare') && of('onoffadj') != null ? Math.max((100 * c.min) / of('minshare') - c.min, 1) : 0
      c.both = off ? (c.min * off) / (c.min + off) : 0
      c.stat = {}
      for (const [k, [where, n]] of Object.entries(LOOK)) {
        const x = typeof where === 'function' ? where(c) : of(where), m = n === 'own' ? c.own(where) : c[n]
        if (x == null || !(m > 0)) continue
        c.stat[k] = [x, m]
        const t = (means[`${y} ${c.pos} ${k}`] ||= [0, 0])
        t[0] += x * m; t[1] += m
      }
      // [value, sample] of every stat he has; one with no sample of its own counts for his possessions
      const file = deep.players[p.id]?.season || []
      c.all = names.map((k) => { const x = k.startsWith('x_') ? file[place[k]] : p.m?.[k]?.season && [p.m[k].season.v, p.m[k].season.n]; return x && x[0] != null && (x[1] ?? c.poss) > 0 ? [x[0], x[1] ?? c.poss] : null })
      const sums = (middle[`${y} ${c.pos}`] ||= names.map(() => [0, 0]))
      c.all.forEach((x, i) => { if (x) { sums[i][0] += x[0] * x[1]; sums[i][1] += x[1] } })
      if (of('height') != null) (tall[c.pos] ||= []).push(of('height'))
      if (!by.has(p.id)) by.set(p.id, new Map())
      by.get(p.id).set(y, c)
    }
  }
  for (const k in tall) { const a = tall[k].sort((x, y) => x - y), h = a.length >> 1; tall[k] = a.length % 2 ? a[h] : (a[h - 1] + a[h]) / 2 }
  // games missed for each kind of reason, as a share of that season (injuries.json)
  const lost = (id, y) => { const v = missed?.seasons[y]?.[id], n = y === missed?.live ? missed.games : GAMES[y] || 82; return Object.fromEntries(['heals', 'lasts', 'nags', 'sat'].map((k, i) => [k, v ? Math.min(v[i] / Math.max(n, 1), 1) : 0])) }
  // share of the season after `y` still to miss with a torn ACL, Achilles or knee tendon: it takes a year from the day
  const DAY = 864e5, start = (q) => Date.UTC(q, ...(q === 2011 ? [11, 25] : q === 2020 ? [11, 22] : [9, 21])), end = (q) => Date.UTC(q + 1, ...(q === 2020 ? [4, 16] : [3, 12]))
  const torn = (id, y) => { const day = missed?.torn?.[y]?.[id]; return day ? Math.min(Math.max((Date.parse(day) + 365 * DAY - start(y + 1)) / (end(y + 1) - start(y + 1)), 0), 1) : 0 }
  // 1 when he lost 20 games in a row of season `y` to one, or was not back from one when it ended
  const tore = (id, y) => +(!!missed?.torn?.[y]?.[id] || (missed?.seasons[y]?.[id]?.[4] || []).some(([k]) => ['acl', 'achilles_tear', 'tendon_tear'].includes(k)))
  // minutes a game his coaches added in his last three playoffs (playoffs.json), an older one counting for less
  const po = (id, y) => { const f = playoffs || {}, top = f[y] ? y : y - 1; return [1, 0.7, 0.49].reduce((t, w, j) => t + w * (f[top - j]?.[id] || 0), 0) / 3 }
  // each of those stats from the average at his position, over every season to `y`, a possession then worth as much as one now
  const kept = {}
  const record = (id, y) => (kept[`${id} ${y}`] ||= (() => {
    const mine = [...(by.get(id)?.values() || [])].filter((c) => c.y <= y)
    return Object.fromEntries(names.map((k, i) => {
      const seen = mine.filter((c) => c.all[i]), n = seen.reduce((t, c) => t + c.all[i][1], 0)
      return [`all_${k}`, seen.reduce((t, c) => { const [sum, much] = middle[`${c.y} ${c.pos}`][i]; return t + c.all[i][1] * (c.all[i][0] - sum / much) }, 0) / (n + every[k])]
    }))
  })())
  return { by, tall, lost, torn, tore, po, rapm, record, mean: (y, pos, k) => { const t = means[`${y} ${pos} ${k}`]; return t ? t[0] / t[1] : null } }
}

/* His last RAPM on file as year `z` stood, two years back at most. */
const fitAt = (H, id, z) => [z, z - 1, z - 2].map((q) => H.rapm?.(id, q)).find(Boolean) || null
/* BPM over his position as year `z` ended, older seasons and the average mixed in the way LOOK has it. */
const bpmAt = (H, mine, z) => {
  const [, , back, k0] = LOOK.bp, seen = [...Array(8).keys()].map((j) => [j, mine.get(z - j)]).filter(([, q]) => q?.stat.bp)
  return seen.reduce((t, [j, q]) => t + back ** j * q.stat.bp[1] * (q.stat.bp[0] - H.mean(z - j, q.pos, 'bp')), 0) / seen.reduce((t, [j, q]) => t + back ** j * q.stat.bp[1], k0)
}
/* A RAPM fit starts from zero and is as sure as its possessions. The unsure part goes to what his BPM usually comes with, plus half of what he was
   beyond that in the fit three years before, itself only as far as that one was sure. */
const madeUp = (fit, bpm, old, bpmOld) => [0, 1].map((n) => {
  const usual = (v) => USUAL_RAPM[n][0] + USUAL_RAPM[n][1] * v, sure = (f) => f[2] / (f[2] + HALF_WAY[n])
  return fit[n] + (1 - sure(fit)) * (usual(bpm) + (old ? (old[n] - sure(old) * usual(bpmOld)) / 2 : 0))
})

/* What to expect of him in each of the next five seasons, from [how long before next season it was, sample, distance from the average] for every season he
   has. They are taken in one at a time: each moves what is expected of every other season, more when they are close together and less when its sample
   leaves it to luck. (forecast.py solves for all of them at once.) `share`: how much of what next season rests on is the first of them, if `first`. */
export function expected(seasons, [stays, keeps, half], first = false) {
  const at = [...seasons.map(([when]) => when), 0, -1, -2, -3, -4], m = seasons.length
  const tie = at.map((x) => at.map((y) => stays + (1 - stays) * keeps ** Math.abs(x - y)))
  // three at once: what he did, and what a 1 in the first season, or in all of them, would do
  const said = at.map(() => [0, 0, 0])
  seasons.forEach(([, n, off], i) => {
    const mine = [...tie[i]], all = mine[i] + half / n, off3 = [off, +(first && !i), 1].map((v, c) => v - said[i][c])
    at.forEach((_, r) => { const pull = mine[r] / all; off3.forEach((v, c) => { said[r][c] += pull * v }); mine.forEach((v, c) => { tie[r][c] -= pull * v }) })
  })
  return { ahead: said.slice(m).map(([v]) => v), share: m ? said[m][1] / said[m][2] : null }
}

/* One player as he stands after year `y`, `part` of which has been played. null when he has not played in three years. `never`: as if he had not
   lost a game hurt in his last three seasons: each one is played for the minutes he had been getting, that season and the four before it. */
export function stands(H, id, y, part, pick, never) {
  const mine = H.by.get(id), year = mine && [y, y - 1, y - 2].find((q) => mine.has(q))
  if (year == null) return null
  const c = mine.get(year), gap = y - year, s = {}
  const been = (j) => { const q = mine.get(y - j); return q ? { ms: q.min / (48 * q.games), gs: q.gp / q.games, mp: q.min / Math.max(q.gp, 1), in: 1, ...H.lost?.(id, y - j) } : { ms: 0, gs: 0, mp: 0, in: 0, ...H.lost?.(id, y - j) } }
  const put = [0, 1, 2].map((j) => {
    const q = been(j), older = [0, 1, 2, 3, 4].map((k) => [0.35 ** k * been(j + k).gs, been(j + k).mp]), all = older.reduce((t, [w]) => t + w, 0)
    if (!never || !all) return { share: 0, mp: 0 }
    return { share: q.in && y - j >= 2010 ? Math.min(Math.max(1 - q.gs - (q.sat || 0), 0), 1) : Math.min((q.heals || 0) + (q.lasts || 0) + (q.nags || 0), 1), mp: older.reduce((t, [w, m]) => t + w * m, 0) / all }
  })
  for (const [k, [, , back, k0]] of Object.entries(LOOK)) {
    let sum = 0, n = k0, now = 0
    const seen = []
    for (let j = 0; j < 8; j++) {
      const q = mine.get(y - j), x = q?.stat[k]
      if (!x) continue
      const w = x[1] * back ** (j ? j - (1 - part) / 2 : 0)
      sum += w * (x[0] - H.mean(y - j, q.pos, k)); n += w
      if (!j) now = w
      seen.push([j ? j + 1 : 1 + (1 - part) / 2, x[1], x[0] - H.mean(y - j, q.pos, k)])
    }
    if (k === 'mpg') put.forEach((q, j) => { if (!q.share) return; const w = q.share * (GAMES[y - j] || 82) * (j ? back ** (j - (1 - part) / 2) : part); sum += w * (q.mp - H.mean(y - j, c.pos, k)); n += w })
    s[k] = { off: sum / n, mean: H.mean(y, c.pos, k), evidence: n - k0, share: n > k0 ? now / (n - k0) : null, ...(TRUST[k] && expected(seen, TRUST[k], !gap && !!c.stat[k])) }
  }
  const raw = [0, 1, 2, 3].map((j) => {
    const q = been(j), { share, mp } = put[j] || {}
    if (!never || j > 2) return q
    return { ...q, heals: 0, lasts: 0, nags: 0, in: share > 0.3 ? 1 : q.in, gs: q.gs + share, ms: q.ms + (share * mp) / 48, mp: share ? (q.gs * q.mp + share * mp) / (q.gs + share) : q.mp }
  })
  // his team's last 82 games: this season's, then the end of the one before
  const rolling = [0, 1, 2].map((j) => { const a = raw[j], b = raw[j + 1]; return part < 1 && b.in ? { in: a.in, ...Object.fromEntries(['ms', 'gs', 'mp', ...WHY].map((k) => [k, part * (a[k] || 0) + (1 - part) * (b[k] || 0)])) } : a })
  // his role: minutes a team game in the games he could play. A game lost hurt is no part of it, and one missed with no reason on file only
  // for a bench player (all of it to 16 minutes a game, none from 24). A season lost hurt nearly whole takes the last one's
  const role = raw.map((q, j) => {
    const log = y - j >= 2010, filed = Math.min((q.heals || 0) + (q.lasts || 0) + (q.nags || 0), 1), idle = q.sat || 0, benched = idle * Math.min(above(24, q.mp) / 8, 1)
    const hurt = q.in && log ? Math.min(Math.max(1 - q.gs - idle, 0), 1) : filed, could = q.gs + (log ? benched : 0)
    return { role: q.gs > 0 ? ((q.mp / 48) * q.gs) / Math.max(could, 0.01) : 0, mp: q.mp, could, hurt, sat: benched, in: +(!!q.in || hurt > 0.3), lost: hurt > 0.3 && q.gs < 0.12 }
  })
  for (const j of [2, 1, 0]) if (role[j].lost) for (const k of ['role', 'mp']) role[j][k] = Math.max(role[j][k], role[j + 1][k])
  const exp = (c.p.exp ?? 5) + gap
  if (part < 1) {
    // a season under way moves his role from last season's, five games of it counting as much as all of that one
    const [n, l] = role, blend = (k, share) => { const g = 82 * part * share; return l[k] + (g / (g + 5)) * (n[k] - l[k]) }
    if (exp > 1 && l.in) [n.role, n.mp] = [blend('role', n.could), blend('mp', raw[0].gs)]
    n.hurt *= part
  }
  // two of his last three seasons 40% lost hurt or more, one torn ACL, Achilles or knee tendon over two of them counting once
  const bad = [0, 1, 2].map((j) => role[j].hurt >= 0.4), torn2 = [0, 1, 2].map((j) => H.tore?.(id, y - j) || 0)
  const repeat = +(bad.filter(Boolean).length - [0, 1].filter((j) => bad[j] && bad[j + 1] && torn2[j] && torn2[j + 1]).length >= 2)
  const lately = rolling.map((n, j) => ({ ...n, role: role[j].role, can: role[j].mp, known: role[j].in, idle: role[j].sat }))
  // how much he has played: possessions, each season back .45 of the one after it, this one at its pace. A star, all of it from a rating of 3 and
  // none at 2, has the games he lost hurt counted as played at his role. Half of them for a good young regular: all of that half to 27 years old, none
  // from 30, all of it from a rating of 1.5, none at 0, and all of it if he played 30 minutes a game in one of the last three seasons, none at 24
  const rated = (s.bp.off + s.rt.off) / 2, age = (c.p.age ?? 27 - gap) + gap, share = (v, from, to) => Math.min(above(v, from) / (to - from), 1)
  const star = Math.max(Math.min(above(rated, 2), 1), ((1 - share(age, 27, 30)) * share(rated, 0, 1.5) * share(Math.max(role[0].mp, role[1].mp, role[2].mp), 24, 30)) / 2)
  const upTo = (j) => {
    const filed = j < 3 && never ? put[j].share * put[j].mp * 82 * 2.08 : j < 3 ? Math.min((raw[j].heals || 0) + (raw[j].lasts || 0) + (raw[j].nags || 0), 1) * star * role[j].role * 82 * 48 * 2.08 : 0
    return (mine.get(y - j)?.poss || 0) / (j ? 1 : part) + filed
  }
  const proven = [0, 1, 2, 3, 4, 5, 6, 7].reduce((sum, j) => sum + 0.45 ** j * upTo(j), 0)
  // with a season under way, the possessions he is short of a full one at his role, for the part of it still to come
  const owed = part < 1 ? (1 - part) * above(role[0].role * 82 * 48 * 2.08, upTo(0)) : 0
  // this season's RAPM counts for as much of the season as has been played; the rest is the last one before it, or what men like him had
  // his RAPM as it stands and, with a season under way, as it stood when that began: each held against the one three seasons before it
  const whole = (fit, z) => (fit ? madeUp(fit, s.bp.off, fitAt(H, id, z - 3), bpmAt(H, mine, z - 3)) : [0, 1].map((n) => NO_RAPM[n][0] + NO_RAPM[n][1] * s.bp.off + NO_RAPM[n][2] * s.onoff.off))
  const last = fitAt(H, id, y), stand = whole(last, y), stood = part < 1 ? whole(H.rapm?.(id, y - 1) || H.rapm?.(id, y - 2), y - 1) : stand
  return { id, s, proven, owed, lately, repeat, torn: (!never && H.torn?.(id, y)) || 0, tear: (!never && H.tore?.(id, y)) || 0, due: raw[0].mp, po: H.po?.(id, y) || 0, own: !!last, every: H.record?.(id, y) || {}, rapm: [0, 1].map((n) => part * stand[n] + (1 - part) * stood[n]), played: year === y, pos: c.pos, age: c.p.age == null ? 27 : c.p.age + gap, exp: (c.p.exp ?? 5) + gap, ht: c.of('height') ?? H.tall[c.pos] ?? 79, wt: c.of('strength') ?? 215, lp: Math.log(pick || 75) - 3.2 }
}

/* The same man with the RAPM and on/off his BPM usually comes with. No change when he has no RAPM of his own. */
export const boxOnly = (b) => (b.own ? { ...b, rapm: [-0.137 + 0.513 * b.s.bp.off, 0.018 + 0.131 * b.s.bp.off], s: { ...b.s, onoff: { ...b.s.onoff, off: 0.403 + 0.675 * b.s.bp.off, ahead: Array(5).fill(0.403 + 0.675 * b.s.bp.off) } } } : b)

/* The same man without the torn ACL, Achilles or knee tendon he is coming back from. */
export const unhurt = (b) => ({ ...b, tear: 0 })

/* What his minutes are read from, for a level and an age. */
const forMinutes = (b, level, a) => {
  const off = (k) => b.s[k].off, young = above(23, b.age), old = above(a, 30), older = above(a, 34), know = Math.log(b.proven + b.owed * Math.min(above(level, 2), 1) + 500), play = (off('mpg') + b.s.mpg.mean) / 48
  const [n0, n1, n2] = b.lately, good = Math.max(level, 0), first = +(b.exp < 1.5), second = +(b.exp >= 1.5 && b.exp < 2.5), slot = slotOf(b)
  return {
    po: b.po, young_po: (b.po * Math.min(above(27.5, b.age), 3)) / 3, sat: (n0.idle + n1.idle / 2 + n2.idle / 4) * play,
    role0: n0.role, role1: n1.role, role2: n2.role, in0: n0.known, in1: n1.known, in2: n2.known, mp0: n0.can, mp1: n1.can, low: above(0.2, n0.role),
    age: a - 27, young, old, older, young_role: young * n0.role, old_role: old * n0.role, older_role: older * n0.role, level, good, poor: Math.min(level + 3, 0),
    level_role: level * n0.role, level_old: level * old, sample: know, level_sample: level * know, good_old: Math.min(good, 3) * old,
    first, second, first_role: first * n0.role, second_role: second * n0.role, pick_role: slot * n0.role, pick_new: (slot * 1000) / (1000 + b.proven),
    pick: slot, exp: Math.min(b.exp, 12), height: b.ht - 79, weight: (b.wt - 215) / 10, weight_old: ((b.wt - 215) / 10) * old,
    usg: off('usg'), usg_good: off('usg') * Math.min(good, 3),
  }
}
const slotOf = (b) => b.lp * Math.min(Math.max((4 - b.exp) / 3, 0), 1)

/* What his level `h` seasons ahead is read from: what to expect of each stat by then, and his minutes a game as they stand. */
function forLevel(b, h = 1) {
  const s = b.s, off = (k) => (s[k].ahead ? s[k].ahead[h - 1] : s[k].off), a = b.age, young = above(23, a), old = above(a, 30), older = above(a, 34)
  const know = Math.log(b.proven + 500)
  return {
    ...Object.fromEntries(['tsa', 'usg', 'ast', 'tov75', 'oreb', 'dreb', 'stl', 'blk', 'a3', 'fta', 'onoff', 'bp', 'rt'].map((k) => [k, off(k)])),
    eff: 2 * (off('tsa') + s.tsa.mean) * off('ts'), sh3: off('sh3') * Math.max(off('a3') + s.a3.mean, 0), ft: off('ft') * Math.max(off('fta') + s.fta.mean, 0),
    age: a - 27, young, old, older, pick: slotOf(b), exp: b.exp, mpg: off('mpg'), sample: know,
    young_usg: young * off('usg'), young_bp: young * off('bp'), old_bp: old * off('bp'), old_stl: old * off('stl'), old_fta: old * off('fta'),
    rapm_o: b.rapm[0], rapm_d: b.rapm[1], star: above(off('bp'), 2), superstar: above(off('bp'), 4), height: b.ht - 79, Wing: +(b.pos === 'Wing'), Forward: +(b.pos === 'Forward'), Center: +(b.pos === 'Center'),
  }
}

/* What a line says. The part that comes from the stats on file is the same at every age and for every "what if", so it is added up once a man and a line. */
const LINES = new WeakMap(), ADDED = new WeakMap(), AVERAGE = {}
function line(m, v, every = AVERAGE) {
  const sum = (list, from) => list.reduce((t, [k, w]) => { if (!(k in from)) throw new Error(`no input ${k}`); return t + w * from[k] }, 0)
  if (!LINES.has(m)) { const all = Object.entries(m.by), old = ([k]) => k.startsWith('all_'); LINES.set(m, [all.filter((x) => !old(x)), all.filter(old)]) }
  if (!ADDED.has(every)) ADDED.set(every, new Map())
  const [main, file] = LINES.get(m), added = ADDED.get(every)
  if (!added.has(m)) added.set(m, sum(file, every))
  return m.at + sum(main, v) + added.get(m)
}

/* His level and minutes in each of the next five seasons. `whole`: the same man never hurt, whose minutes are used where they are more. */
export function ahead(b, model, whole) {
  const a = b.age
  let before = Infinity
  return model.ahead.map((h, i) => {
    const level = line(h.level, forLevel(b, i + 1), b.every)
    // a birthday past 30 never adds minutes, and from 32 on no season has more of them than the one before. Past `top`, only `part` of the minutes said count
    const said = (him) => { const minutes = (a) => line(h.minutes, forMinutes(him, level, a), him.every); const m = Math.min(minutes(a), minutes(Math.min(a, 34)), minutes(Math.min(a, 30))), [top, part] = h.minutes.top || [1, 1]; return m > top ? top + part * (m - top) : m }
    const m = Math.min(Math.max(said(b), whole ? said(whole) : 0, 0), h.most)
    before = a >= 32 ? Math.min(m, before) : m
    return { level: level + (h.tear || 0) * (b.tear || 0), minutes: before }      // `tear`: not all the way back, the season after one
  })
}

export const HUNDREDS = (82 * 48 * 2.08) / 100      // possessions, in hundreds, for a man who never sits
export const price = (q, p) => q.minutes * (p.a + p.point * HUNDREDS * q.level)

/* The second opinion (trees.json.gz): every tree is walked one player at a time. `t` is the file; an input's step is how many of its cut
   points he is at or above. What the lines say is read to nine places, as forecast.py does, so a man right on a cut falls the same way twice. */
export function secondOpinion(t) {
  const read = (s, wide) => { const b = Buffer.from(s, 'base64'); return wide ? (i) => (wide === 'u' ? b.readUInt16LE(2 * i) : b.readInt16LE(2 * i)) : (i) => b[i] }
  const names = Object.keys(t.cuts), all = t.ahead.map((h) => ({ starts: h.starts, by: read(h.by), cut: read(h.cut), right: read(h.right, 'u'), say: read(h.say, 'i') }))
  const step = (k, v) => { const c = t.cuts[k]; let lo = 0, hi = c.length; while (lo < hi) { const m = (lo + hi) >> 1; if (c[m] <= v) lo = m + 1; else hi = m } return lo }
  return (b, i, line) => {
    const now = (b.s.bp.off + b.s.rt.off) / 2, x = { ...forMinutes(b, now, b.age), ...forLevel(b), now, pounds: b.wt, line: Math.round(line * 1e9) / 1e9 }
    const steps = names.map((k) => { if (!Number.isFinite(x[k])) throw new Error(`no input ${k}`); return step(k, x[k]) }), h = all[i]
    return h.starts.reduce((sum, n) => { while (h.by(n) !== 255) n += steps[h.by(n)] <= h.cut(n) ? 1 : h.right(n); return sum + h.say(n) }, 0) / h.starts.length / 1e4
  }
}

/* A season worth w by wins at the price a contender can pay: put on one in place of a man any team can have, part of it for how much likelier a title gets and
   the rest for wins. minutes: his share of 48; titles: the model's own odds (step, curve); price: a and point as below, what a chance costs (`titles`), `free`, the points a game
   an average starter, who plays 34, is above that man, and `load` more for each point of `usage` over the average at his position. market: `under`, the points per 100
   below the average where a minute stops counting, and `titles`, that part. `off` is how many
   points a game a forecast like his misses by: the price is then averaged over everything he may turn out to be, on a bell curve, added up in short
   pieces that never cross a bend. However badly he turns out he costs his team no more than that man: he sits, and that man plays. */
const NODES = [[0, 128 / 225], ...[[5 - 2 * Math.sqrt(10 / 7), 322 + 13 * Math.sqrt(70)], [5 + 2 * Math.sqrt(10 / 7), 322 - 13 * Math.sqrt(70)]].flatMap(([x, w]) => [[Math.sqrt(x) / 3, w / 900], [-Math.sqrt(x) / 3, w / 900]])]
export function crowned(w, minutes, titles, price, floor, off = 0, usage = 0, market = { under: 2, titles: 0.25 }) {
  const n = titles.curve.length - 1, points = (w - price.a * minutes) / (price.point * HUNDREDS)      // a game, over an average man at his position
  const odds = (x) => {
    const at = Math.min(Math.max(x / titles.step + n / 2, 0), n), lo = Math.floor(at), up = Math.ceil(at)
    return titles.curve[lo] * (1 - at + lo) + titles.curve[up] * (at - lo)
  }
  const night = (48 * minutes) / 34, bad = -market.under * minutes, sits = odds(-price.free), win = (odds(2) - sits) / (2 + price.free)      // bad: points a game, and a game is 100 possessions a side
  const over = (x) => x + night * ((price.load || 0) * usage + price.free * (x >= 0 ? 1 : x <= bad ? 0 : (x - bad) / -bad))
  const pays = (x) => { const v = over(x); return v <= 0 ? 0 : market.titles * (odds(v - price.free) - sits) + (1 - market.titles) * win * v }
  if (!off) return Math.max(price.titles * pays(points), floor)
  // where the line bends: minutes start and finish counting, he passes that man, and every point of the curve
  const meets = (v) => { let lo = -200, hi = 200; for (let i = 0; i < 70; i++) { const m = (lo + hi) / 2; if (over(m) < v) lo = m; else hi = m } return hi }
  const bends = [0, bad, meets(0), ...titles.curve.map((_, i) => (i - n / 2) * titles.step + price.free).filter((v) => v > 0).map(meets)]
  const ends = [...Array(33).keys()].map((i) => i / 2 - 8).concat(bends.map((x) => (x - points) / off)).filter((z) => Math.abs(z) <= 8).sort((a, b) => a - b)
  let said = 0
  for (let i = 1; i < ends.length; i++) for (const [x, much] of NODES) {
    const half = (ends[i] - ends[i - 1]) / 2, z = ends[i - 1] + half * (1 + x)
    said += half * much * pays(points + off * z) * Math.exp((-z * z) / 2) / Math.sqrt(2 * Math.PI)
  }
  return Math.max(price.titles * said, floor)
}
/* What each season is worth as a share of the cap, and how much of it comes from titles in place of wins. Players under 27 end up above
   minutes times level by an amount that depends on their worth, minutes, usage, BPM and best season of the last three. `faded` is what the lines took off for the years past 30, and `back` how much of it he gets back.
   `like` is what the trees say when the lines said w, and how much that counts for. */
export function lift(w, b, [own, plays, usage, bpm, best, below, all = 0, first = 0, second = 0], crown, floor, like, faded = 0, back = 0) {
  const years = Math.min(above(27, b.age), 6), min = b.s.mpg.off + b.s.mpg.mean, top = Math.max(...b.lately.map((n) => n.role))
  const grown = Math.max(w + faded * back + years * (own * w + (min / 36) * (plays + (usage * b.s.usg.off) / 10 + (bpm * b.s.bp.off) / 5) + best * top + below * (top - b.lately[0].role) + all + (b.exp < 1.5 ? first : b.exp < 2.5 ? second : 0)), floor)
  const [said, much] = like ? like(grown) : [grown, 0], both = like ? Math.max((1 - much) * grown + much * said, floor) : grown, worth = crown(both)
  return { worth, titles: worth - both }
}
/* The share of his fade past 30 an older player gets back: 1 is all of it, and never more, so no birthday makes anyone worth more. */
/* The offense he carries, as far as his shooting earns it: use over the average at his position counts in full from average true shooting up and not at all
   from three points under it. Carrying less than the average costs nothing. */
export const carries = (usage, shoots) => (usage <= 0 ? 0 : usage * Math.max(0, Math.min(1, 1 + shoots / 0.03)))
export const givenBack = (b, [all, star]) => Math.max(Math.min(all + (star * above(b.s.bp.off, 2)) / 3, 1), -1)
/* What the best keep of their minutes past 30: the same share of what the lines take off them, learned on minutes. Never more than at 30, nor, from 32
   on, than the season before. */
export const staysOn = (b, on, at30, by) => {
  let before = Infinity
  return on.map((q, i) => { const m = Math.max(q.minutes + above(at30[i].minutes, q.minutes) * givenBack(b, by[i]), 0); before = b.age >= 32 ? Math.min(m, before) : m; return { ...q, minutes: before } })
}
/* His level and minutes in each of the next five seasons, as the card has them. */
export const played = (b, model, whole) => staysOn(b, ahead(b, model, whole), b.age > 30 ? ahead({ ...b, age: 30 }, model, whole && { ...whole, age: 30 }) : ahead(b, model, whole), model.aging_minutes)
/* How many points a game a forecast like his misses by: its square goes up with his minutes, to 10 and to 24 a game, and differently for the young. */
export const miss = (minutes, age, [few, some, fewYoung, someYoung]) => {
  const m = 48 * minutes, young = Math.min(above(27, age), 6) / 6
  return Math.sqrt(Math.max((few + young * fewYoung) * Math.min(m / 10, 1) + (some + young * someYoung) * Math.min(m / 24, 1), 0.01))
}
/* The seasons after the next one, moved for a good young player (in full to 25, not at all from 28) by what such men went on to be worth beyond what was said: one number
   a season, times what he is worth over the minimum and times how near that is to a quarter of the cap, where both stop growing. */
export const cameTo = (w, by, floor, age) => w + by * Math.min(above(w, floor), 0.25) * Math.min(w / 0.25, 1) * Math.min(1, above(28, age) / 3)
export const worths = (b, model, floor, second, titles, whole) => {
  const said = (x, z) => ahead(x, model, z).map((q) => Math.max(price(q, model.price), floor)), ws = said(b, whole), on = played(b, model, whole), at30 = b.age > 30 ? said({ ...b, age: 30 }, whole && { ...whole, age: 30 }) : ws, him = whole || b
  return ws.map((w, i) => lift(w, him, model.growth[i], (v) => (titles ? cameTo(crowned(v, on[i].minutes, titles, model.price, floor, miss(on[i].minutes, b.age, model.price.spread[i]), carries(b.s.usg.off, b.s.ts.off)), model.turned[i], floor, b.age) : v), floor, second && ((g) => [second(him, i, g), TREES_COUNT[i]]), above(at30[i], w), givenBack(b, model.aging[i])))
}

/* A good young regular who lost most of a season: the card says how players like him did after. Not in his price. */
export const lostOne = (b, level) => b.lately[0].gs < 0.45 && b.age < 28 && Math.max(...b.lately.map((n) => n.mp)) >= 25 && level > -0.25 && b.lately[0].in + b.lately[1].in > 0
