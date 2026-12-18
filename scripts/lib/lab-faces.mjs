// Photos for the WCE Lab: every row shows the photo its own Savant page shows, from the same
// source and by the same rule. A row with no photo on its page gets none here either, and the
// Lab draws a plain silhouette (a person) or shield (a team), never initials.
//
// Each season file may carry `hk`, one short key a row, and the entity carries `faces`, a list of
// [prefix, template] pairs: the client takes the first pair whose prefix starts the key and puts
// the rest of the key into {k}. Keys stay short so the gzipped files barely grow.
//
// Where each one comes from:
//   NBA players       the NBA Savant id (cdn.nba.com headshots)
//   NBA, CBB coaches  public/bcs/heads.json, public/cbcs/heads.json.gz (the Coaching pages' headEntry)
//   NFL players       public/football-savant-heads.json (NFL Savant's applyHeads, one photo a season)
//   CBB, CFB players  the card's own photo flag (set in lab-data.mjs), ESPN ids
//   UFC fighters      public/ufc-savant-data.json fighters[id].h (UFC Savant's headURL)
//   College teams     ESPN team logos by the ESPN team id the pages use
//   NBA, NFL teams    league logos by team code
//   International     the player photo already in the file (img); no photo for under-18s
//   NBA GMs, NFL coaches and play-callers: their pages show none, so neither does the Lab

import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'

const readJson = (f) => { const b = readFileSync(f); return JSON.parse((f.endsWith('.gz') ? gunzipSync(b) : b).toString('utf8')) }

const NBA_CDN = 'https://cdn.nba.com/headshots/nba/{k}.png'
const BR = 'https://www.basketball-reference.com/req/202106291/images/headshots/{k}.jpg'
const ESPN_LOGO = 'https://a.espncdn.com/i/teamlogos/ncaa/500/{k}.png'

// NBA team codes to the league's team ids (the logo CDN is keyed by id)
const NBA_TEAM_ID = {
  ATL: 37, BOS: 38, CLE: 39, NOP: 40, CHI: 41, DAL: 42, DEN: 43, GSW: 44, HOU: 45, LAC: 46, LAL: 47, MIA: 48, MIL: 49, MIN: 50, BKN: 51,
  NYK: 52, ORL: 53, IND: 54, PHI: 55, PHX: 56, POR: 57, SAC: 58, SAS: 59, OKC: 60, TOR: 61, UTA: 62, MEM: 63, WAS: 64, DET: 65, CHA: 66,
}
// NFL Savant codes that ESPN spells differently
const NFL_ESPN = { LA: 'lar', WAS: 'wsh', LV: 'lv', JAC: 'jax' }

const startYear = (season) => { const y = parseInt(String(season || ''), 10); return Number.isNaN(y) ? null : y }

// the Coaching pages' headEntry(): the entry in force for a season's start year, else his first
function headEntry(H, id, year) {
  const L = H && H.p && H.p[id]
  if (!L) return null
  let e = null
  for (const x of L) { if (x[0] <= year) e = x; else break }
  return e || L[0]
}
// the Coaching pages' headSrc(), as a key: 'br/<id>' or 'n/<path>' (cdn.nba.com, 260x190)
function coachKey(e) {
  if (!e || e[2] === 2 || !e[1]) return null
  const k = String(e[1])
  if (k.startsWith('br/')) return k
  const m = k.match(/^(\d+)\/(\d+)\/(\d+)$/)
  return m ? `n/${m[1]}/${m[2]}/260x190/${m[3]}` : `n/latest/260x190/${k}`
}
// NFL Savant's headSrc(), as the path after static.www.nfl.com/image/
const NFL_IMG = 'https://static.www.nfl.com/image/'
function nflKey(e, id) {
  if (id === '00-0019596') return '/goat.png' // NFL Savant shows its own photo for him
  if (!e || e[2] === 2 || !e[1]) return null
  const k = String(e[1])
  if (k.startsWith('http')) return k.startsWith(NFL_IMG) ? k.slice(NFL_IMG.length) : null // a full address the page uses as is
  return k.startsWith('u/') ? `upload/f_auto,q_auto,w_420/league/${k.slice(2)}` : `private/f_auto,q_auto,w_420/league/${k}`
}

// per sport and entity: faces (templates), kind, and a key(id, file, i) for rows not already keyed
function rules(sport, publicDir) {
  const lazy = (f) => { let v; return () => (v === undefined ? (v = existsSync(f) ? readJson(f) : null) : v) }
  const bcs = lazy(path.join(publicDir, 'bcs', 'heads.json'))
  const cbcs = lazy(path.join(publicDir, 'cbcs', 'heads.json.gz'))
  const nfl = lazy(path.join(publicDir, 'football-savant-heads.json'))
  const ufc = lazy(path.join(publicDir, 'ufc-savant-data.json'))
  const coachFaces = [['br/', BR], ['n/', NBA_CDN]]
  const R = {
    nba: {
      player: { faces: [['', 'https://cdn.nba.com/headshots/nba/latest/260x190/{k}.png']], key: (id) => (/^\d+$/.test(id) ? id : null) },
      coach: { faces: coachFaces, key: (id, f) => coachKey(headEntry(bcs(), id, startYear(f.season) ?? 9999)) },
      team: { kind: 'team', faces: [['', 'https://cdn.nba.com/logos/nba/16106127{k}/global/L/logo.svg']], key: (id) => { const a = (bcs() && bcs().alias && bcs().alias[id]) || id; return NBA_TEAM_ID[a] ? String(NBA_TEAM_ID[a]) : null } },
      gm: {},
    },
    cbb: {
      player: { faces: [['', 'https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/{k}.png']] },
      coach: { faces: coachFaces, key: (id, f) => coachKey(headEntry(cbcs(), id, startYear(f.season) ?? 9999)) },
      team: { kind: 'team', faces: [['', ESPN_LOGO]], key: (id) => (/^\d+$/.test(id) ? id : null) },
    },
    cfb: {
      player: { faces: [['', 'https://a.espncdn.com/i/headshots/college-football/players/full/{k}.png']] },
      team: { kind: 'team', faces: [['', ESPN_LOGO]], key: (id) => (/^\d+$/.test(id) ? id : null) },
    },
    nfl: {
      player: {
        faces: [['/', '/{k}'], ['', 'https://static.www.nfl.com/image/{k}']],
        key: (id, f) => nflKey(headEntry(nfl(), id, startYear(f.season) ?? 9999), id),
      },
      team: { kind: 'team', faces: [['', 'https://a.espncdn.com/i/teamlogos/nfl/500/{k}.png']], key: (id) => (/^[A-Z]{2,3}$/.test(id) ? NFL_ESPN[id] || id.toLowerCase() : null) },
      coach: {}, caller: {},
    },
    ufc: {
      player: {
        faces: [['', 'https://a.espncdn.com/combiner/i?img=/i/headshots/mma/players/full/{k}.png&w=120&h=88&scale=crop']],
        key: (id) => { const F = ufc() && ufc().fighters; const h = F && F[id] && F[id].h; return h && /^\d+$/.test(String(h)) ? String(h) : null },
      },
    },
  }
  return R[sport] || {}
}

export function addLabFaces({ sport, meta, files, publicDir }) {
  const R = rules(sport, publicDir)
  for (const [ek, E] of Object.entries(meta.entities)) {
    const r = R[ek] || {}
    E.faceKind = r.kind || (/team/.test(ek) ? 'team' : 'person')
    if (!r.faces) continue
    E.faces = r.faces
    let any = 0
    for (const [name, f] of Object.entries(files)) {
      if (!name.startsWith(ek + '/') || !Array.isArray(f.id)) continue
      if (!f.hk && r.key) f.hk = f.id.map((id, i) => r.key(String(id), f, i))
      if (f.hk) {
        if (f.hk.length !== f.id.length) throw new Error(`${ek}/${name}: photo keys do not line up with rows`)
        if (!f.hk.some(Boolean)) delete f.hk
        else any++
      }
    }
    if (!any) delete E.faces
  }
}

// the client's rule, shared so the check can test the exact URLs the page will draw
export function faceUrl(faces, k) {
  if (!faces || !k) return null
  for (const [pre, tpl] of faces) if (k.startsWith(pre)) return tpl.replace('{k}', k.slice(pre.length))
  return null
}
