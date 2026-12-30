/* The second count of the luck on twos away from the rim (pipeline/basketball/contract_value/twos.py), written apart from it: shots are walked game by
   game beside the stretches of play, and every stretch is worked out as it closes. They share only the three tables and the settings below.

     node tools/savant-paid/twos.mjs <shots.json.gz> <season>        compares the count with the one on file
     recount(stints, games, shots)                                   {men: {id: [his side, the other]}, home, all}; tables as parsed files */
import fs from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const PAINT = 'In The Paint (Non-RA)', MID = 'Mid-Range', KINDS = [PAINT, MID]
const objects = (t) => t.rows.map((r) => Object.fromEntries(t.columns.map((c, i) => [c, r[i]])))

export function recount(stints, games, shots) {
  const real = new Set(objects(games).filter((g) => g.type === 'RS').map((g) => g.gid))
  const plays = objects(stints).filter((s) => real.has(s.gid) && s.home5?.length === 5 && s.away5?.length === 5)
  const tries = objects(shots).filter((s) => KINDS.includes(s.zone))
  const espn = tries.some((s) => real.has(s.game_id))
  // every shooter's own: tries and makes from each spot, and the possessions he was on the floor for
  const own = new Map(), floor = new Map(), league = { [PAINT]: [0, 0], [MID]: [0, 0] }
  for (const s of tries) {
    if (!own.has(s.player_id)) own.set(s.player_id, { [PAINT]: [0, 0], [MID]: [0, 0] })
    for (const t of [own.get(s.player_id)[s.zone], league[s.zone]]) { t[0]++; t[1] += s.made ? 1 : 0 }
  }
  for (const p of plays) for (const i of p.home5.concat(p.away5)) floor.set(i, (floor.get(i) || 0) + ((p.poss_home || 0) + (p.poss_away || 0)) / 2)
  const usual = (five, kind) => {
    const l = league[kind][1] / Math.max(league[kind][0], 1); let top = 0, all = 0
    for (const i of five) {
      const [n, made] = own.get(i)?.[kind] || [0, 0], often = 0.002 + (own.has(i) ? n / Math.max(floor.get(i) || 0, 200) : 0.005)
      top += (often * (made + 60 * l)) / (n + 60); all += often
    }
    return top / all
  }
  const byGame = Map.groupBy(tries, (s) => `${s.game_id} ${s.period}`), out = { men: {}, home: 0, all: 0 }
  for (const [key, line] of Map.groupBy(plays, (p) => `${espn ? p.gid : p.nba_gid} ${p.period}`)) {
    line.sort((a, b) => b.start - a.start || b.end - a.end)
    // a shot belongs to the last stretch that began before it on the clock; on the second of a change, to the one that was ending
    const mine = line.map(() => [])
    for (const s of byGame.get(key) || []) {
      let k = 0
      while (k + 1 < line.length && line[k + 1].start > s.seconds_left) k++
      if (s.seconds_left >= line[k].end - 1) mine[k].push(s)
    }
    line.forEach((p, k) => {
      for (const [us, five, them] of [[1, p.home5, p.away5], [0, p.away5, p.home5]]) {
        if (!((us ? p.poss_home : p.poss_away) > 0)) continue
        let lucky = 0
        for (const kind of KINDS) {
          const here = mine[k].filter((s) => !!s.home === !!us && s.zone === kind)
          if (here.length) lucky += 2 * (here.filter((s) => s.made).length - here.length * usual(five, kind))
        }
        if (!lucky) continue
        for (const i of five) (out.men[i] ||= [0, 0])[0] += lucky
        for (const i of them) (out.men[i] ||= [0, 0])[1] += lucky
        out.home += us ? lucky : -lucky; out.all += lucky
      }
    })
  }
  return out
}

const read = (...p) => JSON.parse(gunzipSync(fs.readFileSync(path.join(...p))))
/* How far the count on file (`filed`) is from this one: the most any man's number is off, in points. */
export function apart(season, file, filed) {
  const at = (k) => read(ROOT, 'public', 'bcs', 'data', k, season + '.json.gz'), got = recount(at('stints'), at('games'), read(file)), men = new Set([...Object.keys(got.men), ...Object.keys(filed.men)])
  let most = Math.max(Math.abs(got.home - filed.home), Math.abs(got.all - filed.all))
  for (const i of men) for (const k of [0, 1]) most = Math.max(most, Math.abs((got.men[i]?.[k] ?? 0) - (filed.men[i]?.[k] ?? 0)))
  return { men: men.size, most }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [file, season] = process.argv.slice(2), have = ['twos.json', 'twos_now.json'].map((f) => JSON.parse(fs.readFileSync(path.join(ROOT, 'pipeline', 'basketball', 'contract_value', f))).seasons[season]).find(Boolean)
  const { men, most } = apart(season, file, have)
  console.log(`${season}: ${men} men, the most any number is off is ${most.toFixed(3)} points`)
  process.exit(most < 0.02 ? 0 : 1)
}
