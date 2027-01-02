// What a college player has won: the All-Savant teams and Player of the Year (the country, his conference, freshmen), worked out by the
// page's own code from the season files, and the AP's All-Americans (ap-all-americans.json), who are the voters' and say so.
//   node tools/savant-cbb/accolades.mjs           -> public/cbb/accolades.json.gz, every finished season
//   node tools/savant-cbb/accolades.mjs --check   -> fails if the file is not what the season files say
// The season in progress is not in it: the page works that one out itself, and it moves every night. Rerun it when a season ends or a
// finished season is rebuilt; lists.mjs fails until then.
import { readFileSync, writeFileSync } from 'node:fs'
import { gunzipSync, gzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL, CBB = new URL('../../public/cbb/', import.meta.url)
const read = (p) => JSON.parse(gunzipSync(readFileSync(new URL(p + '.json.gz', CBB))))
const AP = JSON.parse(readFileSync(new URL('./ap-all-americans.json', import.meta.url)))
// The words other pages use for them (the NBA player pages, NBA Draft Savant): short, for a chip under the words "All-Savant". % is the conference,
// whose names are the page's own.
const PAGE = readFileSync(new URL('./page-src/05a-page.js', import.meta.url), 'utf8'), names = (v) => { const m = PAGE.match(new RegExp(`^var ${v}=({[^}]*});`, 'm')); if (!m) throw new Error(`05a-page.js no longer has ${v}`); return new Function(`return ${m[1]}`)() }
const SHORT = { p: 'POY', ps: 'Co-POY', n1: '1st team', n2: '2nd team', n3: '3rd team', fp: 'Freshman of the Year', fps: 'Co-Freshman of the Year', f: 'Freshman team', cp: '% POY', cps: '% Co-POY', c1: '% 1st team', c2: '% 2nd team', c3: '% 3rd team' }
// two men by one name that season: which one the voters meant
const SCHOOL = { '2010-11 Jordan Hamilton': 'Texas', '2013-14 Kyle Anderson': 'UCLA', '2016-17 Justin Jackson': 'North Carolina' }
const plain = (s) => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b/g, '').replace(/[^a-z]/g, '')

/* [season, what, which conference]: p Player of the Year (ps when it is shared, and fps and cps), n1 to n3 the national teams, fp and f the freshmen, cp and c1 to c3 a conference, a1 to a3 the AP */
export function build() {
  const men = {}, lost = [], idx = read('index'), teams = new Map(read('search').teams.map((t) => [String(t[0]), t[1]])), seasons = idx.seasons.filter((s) => s.season !== idx.current).map((s) => s.season).sort()
  const add = (d, i, ...x) => { (men[d.players[i][C.id]] ||= []).push([d.season, ...x]) }
  const won = (d, k, w, ...c) => { for (const r of w ? w.shared : []) add(d, r.i, k + (w.shared.length > 1 ? 's' : ''), ...c) }
  for (const s of seasons) {
    const d = read('s/' + s), t = M.allAmericans(d), P = d.players
    if (!t) continue
    won(d, 'p', M.playerOfYear(d))
    t.national.forEach((five, k) => five.forEach((r) => add(d, r.i, 'n' + (k + 1))))
    won(d, 'fp', M.playerOfYear(d, null, 'Fr'))
    ;(t.cut(null, 'Fr')[0] || []).forEach((r) => add(d, r.i, 'f'))
    for (const c of Object.keys(t.conference).sort()) {
      won(d, 'cp', M.playerOfYear(d, c), c)
      t.cut(c, null).forEach((five, k) => five.forEach((r) => add(d, r.i, 'c' + (k + 1), c)))
    }
    for (const k of ['1', '2', '3']) for (const n of (AP[s] || {})[k] || []) {
      const at = P.map((p, i) => i).filter((i) => P[i][C.qual] && plain(P[i][C.name]) === plain(n) && (!SCHOOL[s + ' ' + n] || teams.get(String(P[i][C.team])) === SCHOOL[s + ' ' + n]))
      if (at.length === 1) add(d, at[0], 'a' + k)
      else lost.push(s + ' ' + n + (at.length ? ' (' + at.length + ' by that name)' : ''))
    }
  }
  // conf27: leagues that took a new name on July 1, 2026
  return { file: { seasons, short: SHORT, conf: names('CONF'), conf27: names('CONF27'), men }, lost }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { file, lost } = build(), body = JSON.stringify(file), out = new URL('accolades.json.gz', CBB)
  if (process.argv.includes('--check')) {
    if (gunzipSync(readFileSync(out)).toString() !== body) { console.error('accolades.json.gz is not what the season files say: run node tools/savant-cbb/accolades.mjs'); process.exit(1) }
    console.log('accolades: up to date')
  } else {
    const z = gzipSync(body, { level: 9 }); z[9] = 255; writeFileSync(out, z)
    console.log(Object.keys(file.men).length, 'men,', file.seasons.length, 'seasons,', z.length, 'bytes; AP names not matched:', lost)
  }
}
