// CBB Savant's Starters or Bench filter: who is which, season by season.
//
// The rule and the count are the Lab's (lab-roles.mjs): a bench player came off the bench in more games than he started, worked out from
// the starting five in every game log. This writes the answer for each season into dist/cbb/roles/<season>.json.gz, which every player
// list on CBB Savant reads beside its own file (05h-lists.js, rolesOf).
//
//   {season, start: {id: [starts, games]}, bench: {id: [starts, games]}}    a man in neither: the missing lineups could change his answer
//   {season, why}                                                           too many lineups missing to split that season
//
// Made in each build from the logs that ship with it, so it can't fall behind and nobody keeps a list. Nothing is stored in git. If this
// step fails the build goes on with a warning, and the lists show no Role menu.
//
// `node --test tools/savant-cbb/roles.mjs` counts it again another way.
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import { cbbRoles } from './lab-roles.mjs'

export function seasonRoles(cbb, season) {
  const d = JSON.parse(gunzipSync(readFileSync(path.join(cbb, 's', `${season}.json.gz`))))
  const at = Object.fromEntries(d.cols.map((c, i) => [c, i]))
  const R = cbbRoles({ root: cbb, season, rows: d.players.map((p) => ({ id: p[at.id], gp: p[at.gp], gs: p[at.gs], q: p[at.qual] })) })
  if (R.roleWhy) return { season, why: R.roleWhy }
  const out = { season, start: {}, bench: {} }
  d.players.forEach((p, i) => { if (R.role[i] != null) out[R.role[i] ? 'start' : 'bench'][p[at.id]] = [R.gs[i], R.gg[i]] })
  return out
}

export const roleSeasons = (cbb) => readdirSync(path.join(cbb, 's')).map((f) => /^(\d{4}-\d{2})\.json\.gz$/.exec(f)).filter(Boolean).map((m) => m[1]).sort()

export default function cbbRolesPlugin() {
  let root, dist
  return {
    name: 'wce-cbb-roles',
    apply: 'build',
    configResolved(c) { root = c.root; dist = path.resolve(c.root, c.build.outDir) },
    closeBundle: {
      sequential: true,
      handler() {
        try {
          const cbb = path.join(root, 'public', 'cbb'), dir = path.join(dist, 'cbb', 'roles'), S = roleSeasons(cbb)
          mkdirSync(dir, { recursive: true })
          let bytes = 0
          for (const s of S) { const b = gzipSync(JSON.stringify(seasonRoles(cbb, s)), { level: 9 }); bytes += b.length; writeFileSync(path.join(dir, `${s}.json.gz`), b) }
          console.log(`  CBB roles: ${S.length} seasons, ${Math.round(bytes / 1024)} KB`)
        } catch (e) { this.warn(`CBB roles not written, the player lists will have no Starters or Bench menu: ${e.message}`) }
      },
    },
  }
}
