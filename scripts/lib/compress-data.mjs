// Ship the big Savant data files gzipped.
//
// public/ holds ~137 MB of JSON that four pages fetch. Vercel counts build output toward
// Deployment Storage, and it keeps the last 20 production and 20 preview deployments no
// matter what the retention policy says — so at 215 MB a deployment, the floor alone was
// ~8.6 GB of a 10 GB allowance.
//
// This compresses those four files into dist/ and drops the originals. vercel.json rewrites
// /savant-data.json → /savant-data.json.gz and sets Content-Encoding: gzip, so the browser
// decompresses it transparently and the pages keep fetching the same URLs. Nothing in the
// repo or in the refresh bots changes: git still stores plain JSON, which also keeps the
// daily data commits small.
//
// Bonus: NBA Savant now downloads ~10 MB instead of 64.5 MB before it can render.
//
// The same treatment goes to NFL Savant's packed game lines: every finished season's
// week-by-week numbers, public/football-weekly/<season>/pack-NN.json, a hundred files a
// season back to 1999. That is 57 MB as JSON and 14 MB gzipped, in every one of those forty
// deployments. They are matched by pattern rather than listed, because a season joins them
// by itself when it ends; vercel.json carries the matching pattern rewrite. The season in
// progress is small per-player files that change twice a day, and is left alone.
//
// And to the three kinds of file the October 2026 additions brought, each fetched whole and
// only when a reader opens the view that needs it:
//   football-weekly/<season>/form-<n>.json   everyone's last 4, 8 and 17 games
//   football-splits/<season>.json            situational splits, one file a season
//   football-pace/w<NN>.json                 same-point-in-the-season baselines
// 17 MB as JSON, about 5 MB gzipped. Their index.json files are tiny and stay as they are.
//
// Those additions also made the season archive, the game lines and the connector's files
// bigger: 27 MB more per deployment in all, which is over a gigabyte across the forty Vercel
// keeps. NBA Savant's shot charts pay for it. public/shots/<player id>.json is two
// thousand files and 58 MB that were going out as plain JSON; gzipped they are 20 MB, so a
// deployment is smaller after the additions than it was before them.

import { existsSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gzipSync } from 'node:zlib'
import { sideJob } from './side-work.mjs'

// Only files big enough to be worth it, and only ones fetched as whole documents.
export const COMPRESSED = [
  'bcs/index.json',
  'bcs/board.json',
  'savant-data.json',
  'football-savant-data.json',
  'ufc-savant-data.json',
  'ufc-savant-fights.json',
]

// football-weekly/<season>/pack-NN.json and form-N.json — keep in step with the rewrites
// in vercel.json.
const SEASON_DIR = /^\d{4}$/
const PACK_FILE = /^(pack|form)-\d+\.json$/
// football-splits/<season>.json, football-pace/wNN.json and shots/<player id>.json, likewise.
// savant-ext/{s,panels}/<season>.json and savant-ext/p/<player id>.json: NBA Savant's
// October 2026 additions (pipeline/basketball/ext_files.py), fetched whole when a reader opens a
// season or a player.
// bcs/c/<coach>.json: NBA Coaching Savant's coach pages (pipeline/basketball/coaching/build.py);
// its team-season and Data Room files are committed already gzipped and served by the same rewrites.
const FLAT = [['football-splits', /^\d{4}\.json$/], ['football-pace', /^w\d{2}\.json$/], ['shots', /^\d+\.json$/],
  ['savant-ext/s', /^\d{4}-\d{2}\.json$/], ['savant-ext/panels', /^\d{4}-\d{2}\.json$/], ['savant-ext/p', /^\d+\.json$/],
  ['savant-ext/age', /^\d+\.json$/],
  ['bcs/c', /^[a-z0-9]+\.json$/]]

export function weeklyPacks(dist) {
  const root = path.join(dist, 'football-weekly')
  if (!existsSync(root)) return []
  const out = []
  for (const season of readdirSync(root)) {
    if (!SEASON_DIR.test(season)) continue
    const dir = path.join(root, season)
    if (!statSync(dir).isDirectory()) continue
    for (const f of readdirSync(dir)) {
      if (PACK_FILE.test(f)) out.push(`football-weekly/${season}/${f}`)
    }
  }
  return out
}

export function flatFiles(dist) {
  const out = []
  for (const [dir, pattern] of FLAT) {
    const root = path.join(dist, dir)
    if (!existsSync(root)) continue
    for (const f of readdirSync(root)) if (pattern.test(f)) out.push(`${dir}/${f}`)
  }
  return out
}

const mb = (n) => (n / 1048576).toFixed(1)

export function compressData(dist) {
  const done = []
  for (const name of [...COMPRESSED, ...weeklyPacks(dist), ...flatFiles(dist)]) {
    const file = path.join(dist, name)
    if (!existsSync(file)) continue
    const raw = statSync(file).size
    const gz = gzipSync(readFileSync(file), { level: 6 })
    writeFileSync(`${file}.gz`, gz)
    rmSync(file)
    done.push({ name, raw, gz: gz.length })
  }
  return done
}

export default function compressDataPlugin() {
  let dist
  return {
    name: 'wce-compress-data',
    apply: 'build',
    configResolved(c) { dist = path.resolve(c.root, c.build.outDir) },
    async closeBundle() {
      const done = (await sideJob(dist, 'compress')) || compressData(dist)   // done beside the rest of the build (side-work.mjs)
      if (!done.length) return
      const raw = done.reduce((s, d) => s + d.raw, 0)
      const gz = done.reduce((s, d) => s + d.gz, 0)
      console.log(`  data: ${done.length} files gzipped, ${mb(raw)} MB → ${mb(gz)} MB (${Math.round(100 - (100 * gz) / raw)}% smaller)`)
    },
  }
}
