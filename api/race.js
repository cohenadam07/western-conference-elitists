// api/race.js — Flappy Hoops online races: the party's storage and its one endpoint. The rules
// (lobby, vote, nine holes, boards, tickets) are in ./_race.js; read that first.
//
// Redis (the same Upstash the rest of the site uses), one hash per party, fhr:<CODE>:
//   v            the party's version: every change to `j` is compare-and-set on it
//   j            the party itself, as JSON (who's in, the phase and its clock, the results)
//   p:<id>       what that player's game last said about itself (overwritten on every poll; only
//                that player writes it, so it never contends): its vote, its flaps so far
//   d:<m>:<h>:<id>   that player's finish on hole h of match m, "steps:flaps:when" (first one stands)
//   e:<m>:<h>:<id>   Knockout (2.13): that player's inputs for the hole, sealed once it's over, "when|inputs" (first stands)
// And outside any party (2.13.3), for 7 days (KO_FLAG_TTL), a Knockout hole worth playing again: its replay had a make that
// was never reported, or it ended while a game still had time on its own clock (_race.js koFlag):
//   fhko:flag:<CODE>:<m>:<h>   the hole's inputs and a short summary, JSON (first stands)
//   fhko:flags                 the keys, newest first (the last 1,000); tools/koflags.mjs reads them back and replays them
//   s:<to>:<from>    a note from one player's game to another's: the handshake that lets the two connect
//                to each other directly (WebRTC: an offer, an answer). Handed over on the addressee's
//                next poll and deleted as it's handed over. Once two games are connected, flaps go
//                straight between them and this endpoint is polled much less.
//
// A poll is ONE Redis command (an EVAL: store my blob, maybe my finish, post and collect notes,
// return the whole hash). Phase changes are a second one (compare-and-set), and only the request
// that notices the deadline pays for it. With everyone connected directly, a four-player match is
// roughly 800 commands; on the fallback (polling about once a second), roughly 2,000.
import { createHmac, randomBytes } from 'node:crypto'
import {
  CODE_RE, ID_RE, TTL, makeCode, newRoom, addPlayer, removePlayer, cleanLive, finValue, parseFin, finField, sealValue, parseSeal, sealField,
  startVote, toLobby, advance, view, cleanNotes, iceServers, diag, KO_FLAG_TTL,
} from './_race.js'
import { hoopsGet, hoopsPost, koSubmitHole, koSubmitMatch, acctOf, loadSim } from './_hoops.js'

// Knockout (2.12): the game's rules, to replay a Knockout hole on the server (server/sim.mjs's koReplay), and which
// hole of which world is which. Loaded once, when the first Knockout hole ends here.
async function koReplayer() {
  try {
    const S = await loadSim()
    if (!S.koReplay) return null
    return { holeOf: (w, h) => { const c = (S.RACE_WORLDS || S.CITIES || []).find((x) => x.id === w); return c ? c.holes[h] : null }, replay: (a) => S.koReplay(a) }
  } catch (e) { console.error('race: no Knockout replay', String((e && e.message) || e)); return null }
}
// A Knockout hole's (or match's) records, once the request that moved the party on has saved it
async function koRecords(room, replayed, finalNow, run) {
  try {
    if (replayed && room.koRec && room.koRec.length) await koSubmitHole(room.koRec, run)
    if (finalNow && room.koMatch && room.koMatch.length) await koSubmitMatch(room.koMatch)
  } catch (e) { console.error('race: Knockout records', String((e && e.message) || e)) }
}

// (2.13.3) A Knockout hole worth playing again, kept 7 days: once, by the request whose write stood
async function koFlagKeep(fl) {
  try {
    const key = `fhko:flag:${fl.code}:${fl.match}:${fl.hole}`
    const set = await redis(['SET', key, JSON.stringify(fl), 'EX', String(KO_FLAG_TTL), 'NX'])
    if (set !== 'OK') return
    await redis(['LPUSH', 'fhko:flags', key]); await redis(['LTRIM', 'fhko:flags', '0', '999']); await redis(['EXPIRE', 'fhko:flags', String(KO_FLAG_TTL)])
    console.warn('race: Knockout hole kept for a look', key, fl.unreported.length ? `${fl.unreported.length} make(s) never reported` : '', fl.early.length ? `ended with ${fl.early.length} game(s) still on the clock` : '')
  } catch (e) { console.error('race: Knockout flag', String((e && e.message) || e)) }
}

const URL_ = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL
const TOKEN = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN
const SECRET = process.env.RACE_SECRET || TOKEN || ''

async function redis(cmd) {
  const r = await fetch(URL_, {
    method: 'POST',
    headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(cmd),
  })
  if (!r.ok) throw new Error('redis ' + r.status)
  return (await r.json()).result
}

const K = (code) => 'fhr:' + code
// store my blob (ARGV 1,2), my finish if I have one and none is stored (ARGV 3,4), my Knockout seal likewise (ARGV
// 7,8), leave my notes for the other games (ARGV 9.. in pairs; only for someone who's in the party, so the hash can't
// be filled with notes to nobody), read it all, and take the notes addressed to me out of it (ARGV 6 is "s:<me>:")
const POLL = `local k = KEYS[1]
if redis.call('EXISTS', k) == 0 then return false end
if ARGV[1] ~= '' then redis.call('HSET', k, ARGV[1], ARGV[2]) end
if ARGV[3] ~= '' then redis.call('HSETNX', k, ARGV[3], ARGV[4]) end
if ARGV[7] ~= '' then redis.call('HSETNX', k, ARGV[7], ARGV[8]) end
local j = redis.call('HGET', k, 'j') or ''
for i = 9, #ARGV, 2 do
  local c = string.find(ARGV[i], ':', 3, true)
  if c and string.find(j, '"id":"' .. string.sub(ARGV[i], 3, c - 1) .. '"', 1, true) then redis.call('HSET', k, ARGV[i], ARGV[i + 1]) end
end
redis.call('EXPIRE', k, tonumber(ARGV[5]))
local all = redis.call('HGETALL', k)
local n = string.len(ARGV[6])
for i = 1, #all, 2 do
  if string.sub(all[i], 1, n) == ARGV[6] then redis.call('HDEL', k, all[i]) end
end
return all`
// write the party if nobody else has since I read it (ARGV: old version, new version, json, ttl, fields to drop...)
const CAS = `local k = KEYS[1]
if redis.call('HGET', k, 'v') ~= ARGV[1] then return 0 end
redis.call('HSET', k, 'v', ARGV[2], 'j', ARGV[3])
for i = 5, #ARGV do redis.call('HDEL', k, ARGV[i]) end
redis.call('EXPIRE', k, tonumber(ARGV[4]))
return 1`
const CREATE = `if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
redis.call('HSET', KEYS[1], 'v', '1', 'j', ARGV[1])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[2]))
return 1`

// Where the games look for a way to each other. With a relay's two settings on the deployment
// (Cloudflare's TURN: RACE_TURN_KEY_ID and RACE_TURN_API_TOKEN), each player is handed short-lived
// credentials for it along with the party, so two games can connect by way of the relay on networks
// where they can't reach each other directly (which turned out to be most of them). The credentials
// are made at most once every ten minutes per server instance and last three hours (as long as a party).
const TURN_ID = process.env.RACE_TURN_KEY_ID || '', TURN_TOKEN = process.env.RACE_TURN_API_TOKEN || ''
let turn = { at: 0, ice: null }
async function iceFor() {
  if (process.env.RACE_ICE || !TURN_ID || !TURN_TOKEN) return iceServers()
  if (turn.ice && Date.now() - turn.at < 600e3) return turn.ice
  try {
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), 2500)
    const r = await fetch(`https://rtc.live.cloudflare.com/v1/turn/keys/${TURN_ID}/credentials/generate-ice-servers`, {
      method: 'POST', signal: ctl.signal,
      headers: { Authorization: `Bearer ${TURN_TOKEN}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ ttl: 3 * 3600 }),
    })
    clearTimeout(timer)
    const j = r.ok ? await r.json() : null
    const list = j && Array.isArray(j.iceServers) ? j.iceServers : null
    if (!list) throw new Error('turn ' + r.status)
    // (browsers won't open port 53, and a url that can't be opened only slows the handshake down)
    const ice = list.map((s) => ({ ...s, urls: [].concat(s.urls || []).filter((u) => !/:53(\?|$)/.test(u)) })).filter((s) => s.urls.length)
    turn = { at: Date.now(), ice: [{ urls: ['stun:stun.l.google.com:19302'] }, ...ice] }
    return turn.ice
  } catch (e) {
    console.error('race: no relay credentials', String((e && e.message) || e))
    return iceServers()
  }
}

const keyFor = (code, id) => createHmac('sha256', SECRET).update(code + ':' + id).digest('hex').slice(0, 20)
const newId = () => randomBytes(6).toString('hex').slice(0, 8)

// The hash, unpacked: the party, everyone's blobs, the finishes of the hole being played, and (for
// `me`) the notes waiting for that player.
function unpack(flat, me) {
  const h = {}
  for (let i = 0; i + 1 < (flat || []).length; i += 2) h[flat[i]] = flat[i + 1]
  let room = null
  try { room = JSON.parse(h.j) } catch { /* a party with no body is no party */ }
  if (!room) return null
  const live = {}, fins = {}, seals = {}, old = [], sig = []
  const mine = `d:${room.match}:${room.hole}:`, mineE = `e:${room.match}:${room.hole}:`
  const inParty = new Set(room.players.map((p) => p.id))
  for (const f in h) {
    if (f.startsWith('p:')) { try { live[f.slice(2)] = JSON.parse(h[f]) } catch { /* skip */ } }
    else if (f.startsWith('d:')) {
      if (f.startsWith(mine)) { const v = parseFin(h[f]); if (v) fins[f.slice(mine.length)] = v }
      if (!f.startsWith(`d:${room.match}:`)) old.push(f)
    } else if (f.startsWith('e:')) {
      if (f.startsWith(mineE)) { const v = parseSeal(h[f]); if (v) seals[f.slice(mineE.length)] = v }
      if (!f.startsWith(mineE)) old.push(f)                // (a hole that's over and replayed: not needed)
    } else if (f.startsWith('s:')) {
      const [, to, from] = f.split(':')
      if (to === me) sig.push({ from, v: h[f] })
      else if (!inParty.has(to) || !inParty.has(from)) old.push(f)     // (a note to or from someone who's gone)
    }
  }
  return { v: h.v, room, live, fins, seals, old, sig, fields: Object.keys(h) }
}

const read = async (code) => unpack(await redis(['HGETALL', K(code)]))
const cas = (code, v, room, drop = []) => redis(['EVAL', CAS, 1, K(code), String(v), String(Number(v) + 1), JSON.stringify(room), String(TTL), ...drop])

// Read the party, change it, write it back; if someone else got there first, read again.
async function mutate(code, fn) {
  for (let t = 0; t < 6; t++) {
    const S = await read(code)
    if (!S) return { error: 'That party is gone.', status: 404 }
    const now = Date.now()
    const r = fn(S, now) || {}
    if (r.error) return r
    if (r.gone) { await redis(['DEL', K(code)]); return { gone: true } }
    const drop = r.drop || []
    if (Number(await cas(code, S.v, S.room, drop)) === 1) return { S, now, extra: r }
  }
  return { error: 'The party is busy. Try again.', status: 503 }
}

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store')
  if (!URL_ || !TOKEN) { res.status(503).json({ error: 'Racing is not set up on this deployment.' }); return }
  if (req.method !== 'POST') {
    // (Flappy Hoops' all-time records: ./_hoops.js)
    if (req.query && req.query.rec) return hoopsGet(req, res)
    // (how a party's games say their links are doing, for whoever has its code)
    const q = String((req.query && req.query.diag) || '').toUpperCase()
    if (CODE_RE.test(q)) {
      try { const S = await read(q); res.status(S ? 200 : 404).json(S ? { ...diag(S.room, S.live, Date.now()), relay: !!(TURN_ID && TURN_TOKEN) || !!process.env.RACE_ICE } : { error: 'No party has that code.' }) }
      catch (e) { res.status(500).json({ error: String((e && e.message) || e) }) }
      return
    }
    res.status(200).json({ ok: true, races: true, relay: !!(TURN_ID && TURN_TOKEN) || !!process.env.RACE_ICE }); return
  }
  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {})
    const a = String(body.a || 'poll')
    const fail = (status, error) => res.status(status).json({ error })
    // (Flappy Hoops accounts and all-time records: ./_hoops.js)
    if (a.startsWith('acct.') || a.startsWith('rec.')) return hoopsPost(body, req, res)

    // ---- start a party --------------------------------------------------------
    if (a === 'create') {
      const now = Date.now(), id = newId()
      for (let t = 0; t < 10; t++) {
        const code = makeCode()
        const room = newRoom(code, now)
        addPlayer(room, id, body.name, now)
        const ac = body.t ? await acctOf(body.t) : null      // (signed in: can hold a Knockout record)
        if (ac) room.players[0].acct = { u: ac.id, n: ac.name }
        if (Number(await redis(['EVAL', CREATE, 1, K(code), JSON.stringify(room), String(TTL)])) === 1) {
          res.status(200).json({ ...view(room, {}, {}, id, now), key: keyFor(code, id), ice: await iceFor() })
          return
        }
      }
      return fail(503, 'Could not open a party. Try again.')
    }

    const code = String(body.code || '').toUpperCase().replace(/[^A-Z]/g, '').slice(0, 4)
    if (!CODE_RE.test(code)) return fail(400, 'That isn’t a party code (four letters).')

    // ---- join one (or come back to it) -----------------------------------------
    if (a === 'join') {
      const back = ID_RE.test(String(body.id || '')) && body.key === keyFor(code, body.id)
      const id = back ? body.id : newId()
      const ac = body.t ? await acctOf(body.t) : null
      // (someone coming back keeps what their game last said: a reload mid-hole still has its flaps)
      const r = await mutate(code, (S, now) => {
        const add = addPlayer(S.room, id, body.name, now)
        if (add.error) return add
        if (ac) add.player.acct = { u: ac.id, n: ac.name }
      })
      if (r.error) return fail(r.status || 400, r.status === 404 ? 'No party has that code.' : r.error)
      res.status(200).json({ ...view(r.S.room, r.S.live, r.S.fins, id, r.now), key: keyFor(code, id), ice: await iceFor() })
      return
    }

    const id = String(body.id || '')
    if (!ID_RE.test(id) || body.key !== keyFor(code, id)) return fail(403, 'Join the party first.')

    // ---- leave ----------------------------------------------------------------
    if (a === 'leave') {
      const r = await mutate(code, (S) => {
        removePlayer(S.room, id)
        if (!S.room.players.length) return { gone: true }
        return { drop: ['p:' + id, ...S.fields.filter((f) => f.startsWith('s:') && f.split(':').slice(1).includes(id))] }
      })
      if (r.error && r.status !== 404) return fail(r.status || 400, r.error)
      res.status(200).json({ ok: true, left: true })
      return
    }

    // ---- the host starts the vote, or takes everyone back to the lobby -----------
    if (a === 'start' || a === 'lobby') {
      const r = await mutate(code, (S, now) => {
        if (S.room.host !== id) return { error: 'Only the host can do that.', status: 403 }
        if (a === 'start') {
          if (S.room.phase !== 'lobby' && S.room.phase !== 'final') return { error: 'A race is already on.', status: 409 }
          const st = startVote(S.room, S.live, body.worlds, now)
          if (st.error) return st
        } else {
          if (S.room.phase !== 'final') return { error: 'The race isn’t over yet.', status: 409 }
          toLobby(S.room)
        }
        // the last match's finishes aren't needed any more
        return { drop: S.fields.filter((f) => f.startsWith('d:') || f.startsWith('e:')) }
      })
      if (r.error) return fail(r.status || 400, r.error)
      res.status(200).json(view(r.S.room, r.S.live, {}, id, r.now))
      return
    }

    // ---- poll: say where I am, hear where everyone is --------------------------
    const now = Date.now()
    const mine = body.me ? cleanLive(body.me, now) : null
    const fv = mine && body.fin ? finValue(body.fin, now, mine.in) : null      // (2.12: the inputs, sealed with the finish)
    const ev = mine && body.end && mine.in !== null ? sealValue(mine.in, now) : null   // (2.13: …and with the hole's end)
    // (notes for the other games: a few at a time, each bounded)
    const notes = cleanNotes(body.sig, id)
    const got = await redis(['EVAL', POLL, 1, K(code), mine ? 'p:' + id : '', mine ? JSON.stringify(mine) : '',
      fv ? finField(mine.m, mine.h, id) : '', fv || '', String(TTL), 's:' + id + ':', ev ? sealField(mine.m, mine.h, id) : '', ev || '',
      ...notes.flatMap((n) => ['s:' + n.to + ':' + id, n.v])])
    let S = got ? unpack(got, id) : null
    if (!S) return fail(404, 'That party is gone.')
    const sig = S.sig
    if (!S.room.players.some((p) => p.id === id)) return fail(410, 'You’re not in that party any more.')
    const was = S.room.match + ':' + S.room.hole
    // (a Knockout hole that may end now: the rules to replay it with)
    const kor = S.room.mode === 'knockout' && (S.room.phase === 'hole' || S.room.phase === 'board') ? await koReplayer() : null
    const final0 = !!S.room.final
    const step = advance(S.room, S.live, S.fins, now, Math.random, kor, S.seals)
    const run = S.room.koRunTmp, replayed = !!S.room.koRecTmp, flag = S.room.koFlagTmp; delete S.room.koRunTmp; delete S.room.koRecTmp; delete S.room.koFlagTmp
    if (step.changed) {
      const drop = step.clear ? S.fields.filter((f) => f.startsWith('d:') || f.startsWith('e:')) : S.old
      if (Number(await cas(code, S.v, S.room, drop)) !== 1) {
        S = await read(code)                 // someone else moved it along first: theirs stands
        if (!S) return fail(404, 'That party is gone.')
      } else {
        // (this request moved it on: the Knockout records it made, once)
        if (S.room.mode === 'knockout') await koRecords(S.room, replayed, !final0 && !!S.room.final, run)
        if (flag) await koFlagKeep(flag)
        if (S.room.match + ':' + S.room.hole !== was) { S.fins = {}; S.seals = {} }   // (a new hole: nobody's in yet)
      }
    }
    // (signed in after joining: the account goes on the player, once)
    if (body.t && S.room.players.some((p) => p.id === id && !p.acct)) {
      const ac = await acctOf(body.t)
      if (ac) { const r = await mutate(code, (Q) => { const p = Q.room.players.find((x) => x.id === id); if (p) p.acct = { u: ac.id, n: ac.name } }); if (r.S) S.room = r.S.room }
    }
    const out = view(S.room, S.live, S.fins, id, now, S.seals)
    if (sig.length) out.sig = sig
    res.status(200).json(out)
  } catch (e) {
    res.status(500).json({ error: String((e && e.message) || e) })
  }
}
