// The real awards a college player won, the ones other people voted for (awards-src.json), matched to CBB Savant's player ids. Our own
// All-Savant teams are never in here: they are accolades.mjs's, and the page keeps the two under separate headings.
//   node tools/savant-cbb/awards.mjs           -> public/cbb/awards.json.gz
//   node tools/savant-cbb/awards.mjs --check   -> fails if the file is not what the sources say, or a name finds no player, or the
//                                                 NCAA's book and ESPN's award lists name different men
// CBB_PUBLIC reads the season files from somewhere else. When a season ends, add it to awards-src.json and run this.
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { gunzipSync, gzipSync } from 'node:zlib'
import { fileURLToPath, pathToFileURL } from 'node:url'
import '../../public/savant-cbb.js'

const C = globalThis.SavantCBB.COL, HOME = new URL('../../public/cbb/', import.meta.url)
const CBB = process.env.CBB_PUBLIC ? pathToFileURL(process.env.CBB_PUBLIC.replace(/\/?$/, '/')) : HOME, OUT = new URL('awards.json.gz', HOME)
const unzip = (u) => JSON.parse(gunzipSync(readFileSync(u))), read = (p) => unzip(new URL(p + '.json.gz', CBB))
const SRC = JSON.parse(readFileSync(new URL('./awards-src.json', import.meta.url)))
// each league's all-conference teams and its other awards, by player id (pipeline/college/conference_awards.py says where each is from)
const CONFS = JSON.parse(readFileSync(new URL('./conference-awards.json', import.meta.url))).seasons
export const CKEY = { t1: 'l1', t2: 'l2', t3: 'l3', def: 'ldef', fr: 'lfr', new: 'lnew', dpoy: 'ldpoy', foy: 'lfoy', newc: 'lnewc', six: 'lsix', mip: 'lmip' }
const LEAGUES = JSON.parse(readFileSync(new URL('./conference-poy.json', import.meta.url))).leagues
export const plain = (s) => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b/g, '').replace(/[^a-z]/g, '')
const school = (s) => plain(String(s).replace(/\(.*?\)/g, '').replace(/\bSt\.$/, 'State').replace(/^St\. /, 'Saint '))
// the NCAA's short names for schools ours spells another way
const SCHOOLS = { sfa: 'stephenfaustin', uncwilmington: 'uncwilmington', southerncalifornia: 'usc', northcarolinastate: 'ncstate', saintjohns: 'saintjohns' }
// the five awards that make a national Player of the Year, in the order the page names them
export const POY = ['ap', 'naismith', 'wooden', 'nabc', 'usbwa']

export function build() {
  const idx = read('index'), names = new Map(read('search').teams.map((t) => [String(t[0]), t[1]])), seasons = idx.seasons.filter((s) => s.season !== idx.current).map((s) => s.season), men = {}, bad = []
  for (const s of seasons) {
    const src = SRC.seasons[s]
    if (!src) { bad.push(`${s}: no awards on file`); continue }
    const P = read('s/' + s).players, at = new Map(), ids = new Set(P.map((p) => String(p[C.id])))
    for (const p of P) { const k = plain(p[C.name]); at.set(k, [...(at.get(k) || []), p]) }
    const find = ([n, sch]) => {
      const all = at.get(plain(n)) || [], want = SCHOOLS[school(sch)] || school(sch), hit = all.filter((p) => school(names.get(String(p[C.team])) || '') === want)
      if (hit.length === 1) return String(hit[0][C.id])
      bad.push(`${s}: ${n}, ${sch}: ${all.length ? 'plays for ' + all.map((p) => names.get(String(p[C.team]))).join(', ') : 'nobody by that name'}`)
      return null
    }
    const add = (id, ...x) => { if (id) (men[id] ||= []).push([s, ...x]) }, won = new Map()
    for (const k of POY) for (const w of src[k] || []) { const id = find(w); if (id) won.set(id, [...(won.get(id) || []), k]) }
    for (const [id, by] of won) add(id, 'poy', by)
    for (const id of (SRC.mop[s] || [])) ids.has(id) ? add(id, 'mop') : bad.push(`${s}: Most Outstanding Player ${id} is not in the season`)
    for (const k of Object.keys(src).filter((k) => !POY.includes(k)).sort()) for (const w of src[k]) add(find(w), k)
    // the second source: ESPN's own list of each award's winner, by player id
    for (const [k, w] of Object.entries(SRC.espn[s] || {})) {
      if (k === 'a1') continue
      const ours = Object.entries(men).filter(([, L]) => L.some((x) => x[0] === s && (POY.includes(k) ? x[1] === 'poy' && x[2].includes(k) : x[1] === k))).map(([id]) => id).sort()
      if (ours.join() !== [...w].sort().join()) bad.push(`${s} ${k}: the NCAA's book gives ${ours.map((i) => i)}, ESPN ${w}`)
    }
  }
  // each league's own Player of the Year, matched by name among the men whose team was in that league that season
  for (const s of seasons) {
    const P = read('s/' + s).players, lg = unzip(new URL(`finish/${s}.json.gz`, HOME)).teams
    for (const [c, by] of Object.entries(LEAGUES)) {
      for (const n of by[s] || []) {
        const hit = P.filter((p) => plain(p[C.name]) === plain(n) && lg[String(p[C.team])]?.c?.[0] === c)
        if (hit.length === 1) (men[String(hit[0][C.id])] ||= []).push([s, 'lpoy', c])
        else bad.push(`${s} league ${c}: ${n}: ${hit.length ? hit.length + ' men by that name' : 'nobody by that name in the league'}`)
      }
      if (!(by[s] || []).length && Object.values(lg).some((t) => t.c && t.c[0] === c)) bad.push(`${s} league ${c}: no Player of the Year on file`)
    }
  }
  // the same league's all-conference teams and other awards, where we have them: he must have been on a team of that league that season
  const lists = {}
  for (const s of seasons) {
    const P = new Map(read('s/' + s).players.map((p) => [String(p[C.id]), p])), lg = unzip(new URL(`finish/${s}.json.gz`, HOME)).teams
    for (const [c, by] of Object.entries(CONFS[s] || {})) {
      if (by.t1) (lists[s] ||= []).push(c)
      for (const [k, L] of Object.entries(by)) for (const w of L) {
        const [id, ...n] = w.split(' '), p = P.get(id)
        if (!CKEY[k]) bad.push(`${s} league ${c}: no such list as ${k}`)
        else if (!p || plain(p[C.name]) !== plain(n.join(' ')) || lg[String(p[C.team])]?.c?.[0] !== c) bad.push(`${s} league ${c} ${k}: ${w} is not a man of that league by our files: run pipeline/college/conference_awards.py read`)
        else (men[id] ||= []).push([s, CKEY[k], c])
      }
    }
  }
  return { file: { seasons, lists, men }, bad }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { file, bad } = build()
  if (process.argv.includes('--check')) {
    const has = existsSync(OUT) ? unzip(OUT) : { men: {}, seasons: [], lists: {} }, only = (m) => JSON.stringify(Object.entries(m).map(([id, L]) => [id, L.filter((x) => file.seasons.includes(x[0]))]).filter(([, L]) => L.length).sort())
    if (only(has.men) !== only(file.men) || file.seasons.some((s) => JSON.stringify(has.lists?.[s]) !== JSON.stringify(file.lists[s]))) bad.push('awards.json.gz is not what the sources say: run node tools/savant-cbb/awards.mjs')
  }
  if (bad.length) { console.error(bad.join('\n')); process.exit(1) }
  if (!process.argv.includes('--check')) { const z = gzipSync(JSON.stringify(file), { level: 9 }); z[9] = 255; writeFileSync(OUT, z) }
  console.log('awards:', Object.keys(file.men).length, 'men,', file.seasons.length, 'seasons')
}
