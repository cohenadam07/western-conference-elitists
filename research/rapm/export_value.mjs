// Module 4 helper: every season's Savant value (the page's own savant-value.js), the stats RAPM is
// compared with, the real All-Savant teams, and the same teams picked by 3-year RAPM x possessions.
//   node research/rapm/export_value.mjs <rapm3 folder> > ~/Basketball-Savant/out/rapm/m4/value.json
import { readFileSync, readdirSync, existsSync } from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import { readPageConfig } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const SV = globalThis.SavantValue
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const pub = path.join(ROOT, 'public')
const html = readFileSync(path.join(pub, 'basketball-savant.html'), 'utf8')
const { posFixId, posFixName } = readPageConfig(html)
const norm = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
const posOf = (p) => posFixId[p.id] || posFixName[norm(p.name)] || p.pos
const data = readSavantDataForChecks(pub)
const model = readValueModel(pub)
const slots = readAllSavantSlots(pub)
const r3dir = path.join(os.homedir(), 'Basketball-Savant/out/rapm', process.argv[2] || 'rapm3_d0.5')
const val = (p, k) => { const c = p.m && p.m[k] && p.m[k].season; return c && Number.isFinite(c.v) ? c.v : null }

const out = {}
for (const season of data.seasons) {
  if (+season.slice(0, 4) < 2003) continue
  const players = ((data.data[season] || {}).players || []).map((p) => ({ ...p, pos: posOf(p) }))
  const res = SV.season(players, model)
  const teams = SV.allSavant(players, res, season, slots, 2)
  const rows = players.map((p) => {
    const v = res.get(p.id) || {}
    return { id: String(p.id), name: p.name, team: p.team, pos: p.pos, q: !!p.qualified, value: v.value ?? null, rate: v.rate ?? null,
      poss: v.poss ?? null, onoffadj: val(p, 'onoffadj'), bpm: val(p, 'bpm'), mpg: val(p, 'mpg') }
  })
  let preview = null
  const f = path.join(r3dir, `${season}.json`)
  if (existsSync(f)) {
    const r3 = JSON.parse(readFileSync(f, 'utf8')).players
    const res2 = new Map()
    for (const [id, v] of res) {
      const r = r3[String(id)]
      // points over average for the season: 3-year RAPM (per 100) x this season's possessions / 100
      const poss = r ? (r.poss_o + r.poss_d) / 2 : 0
      res2.set(id, { ...v, value: r && poss ? (r.t * poss) / 100 : -1e9 })
    }
    preview = SV.allSavant(players, res2, season, slots, 2)
  }
  const slim = (ts) => ts && ts.map((t) => t.map((e) => ({ id: String(e.p.id), name: e.p.name, team: e.p.team, pos: e.pos, slot: e.slot, value: e.v.value })))
  out[season] = { rows, teams: slim(teams), preview: slim(preview), rule: SV.positionless(season, slots) ? 'positionless' : 'G-G-F-F-C' }
}
process.stdout.write(JSON.stringify(out))
