// A college player's Career tab, small.
//
// The tab shows his player rating, Savant value, the parts of his rating and where his shots came from for every season he played. Those
// numbers are in the season files (public/cbb/s/), which hold everybody: a four-year man made a phone download 4.8 MB for a few lines.
// This writes the same lines, made by the page's own code (careerRows in public/savant-cbb.js), into dist/cbb/career/NN.json.gz, one file
// for every two last digits of a player's id, like the career files beside them (public/cbb/p/).
//
// They are made in each build from the season files that ship with it, so they can't fall behind. Nothing is stored in git. If this step
// fails the build goes on with a warning, and the page reads the season files as it did before.
//
// `node --test tools/savant-cbb/ahead.mjs` checks them against the season files.
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import '../../public/savant-cbb.js' // sets globalThis.SavantCBB

const M = globalThis.SavantCBB
const read = (f) => JSON.parse(gunzipSync(readFileSync(f)))

// The page's own first step on a season (05a-page.js, noGhosts): an adjusted number whose raw one is missing is not a number.
export function noGhosts(d) {
  for (const v of Object.values(d.values)) for (const [r, a] of [['r', 'a'], ['rg', 'ag']]) if (v[r] && v[a]) for (let i = 0; i < v[a].length; i++) if (v[r][i] == null) v[a][i] = null
  return d
}

// {last two digits: {id: {season: line}}}, only men with two seasons or more: with one, the page already has it.
export function careers(cbb, seasons) {
  const prtg = read(path.join(cbb, 'registry.json.gz')).stats.find((s) => s.key === 'prtg')
  const files = readdirSync(path.join(cbb, 's')).map((f) => /^(\d{4}-\d{2})\.json\.gz$/.exec(f)).filter((m) => m && (!seasons || seasons.includes(m[1]))).map((m) => m[1]).sort()
  if (!prtg || !files.length) throw new Error('no season files or no player rating in the registry')
  const men = new Map()
  for (const s of files) {
    const d = M.withSeasonValue(noGhosts(read(path.join(cbb, 's', `${s}.json.gz`)))), line = M.careerRows(d, prtg)
    d.players.forEach((p, i) => { const id = String(p[M.COL.id]); if (!men.has(id)) men.set(id, {}); men.get(id)[s] = line(i) })
  }
  const out = {}
  for (const [id, by] of men) if (Object.keys(by).length > 1) ((out[id.slice(-2)] ||= { men: {} }).men[id] = by)
  return out
}

export default function cbbCareersPlugin() {
  let root, dist
  return {
    name: 'wce-cbb-careers',
    apply: 'build',
    configResolved(c) { root = c.root; dist = path.resolve(c.root, c.build.outDir) },
    closeBundle: {
      sequential: true,
      handler() {
        try {
          const all = careers(path.join(root, 'public', 'cbb')), dir = path.join(dist, 'cbb', 'career')
          mkdirSync(dir, { recursive: true })
          let bytes = 0
          for (const [k, v] of Object.entries(all)) { const b = gzipSync(JSON.stringify(v), { level: 9 }); bytes += b.length; writeFileSync(path.join(dir, `${k}.json.gz`), b) }
          console.log(`  CBB careers: ${Object.keys(all).length} files, ${Math.round(bytes / 1024)} KB`)
        } catch (e) { this.warn(`CBB careers not written, the Career tab will read whole seasons: ${e.message}`) }
      },
    },
  }
}
