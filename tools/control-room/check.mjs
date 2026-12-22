// Checks for the Control Room feed's Muse check-ins (api/_status.js): the separate key, what it
// can and can't do, post and snapshot check-ins, the numbers, and staleness. Run:
//   node --test tools/control-room/check.mjs
// Upstash is replaced by an in-memory store; ntfy calls are counted, never sent.

import { test, beforeEach } from 'node:test'
import assert from 'node:assert/strict'

process.env.KV_REST_API_URL = 'https://store.test'
process.env.KV_REST_API_TOKEN = 'store-token'
process.env.WCE_STATUS_KEY = 'wcs_' + 'a'.repeat(48)
process.env.WCE_MUSE_KEY = 'wcm_' + 'b'.repeat(48)
process.env.WCE_NTFY_TOPIC = 'test-topic'
delete process.env.VERCEL_ANALYTICS_TOKEN
delete process.env.VERCEL_ACCESS_TOKEN

/* ---------- a tiny Upstash ---------- */
let db
let pushes
function run([cmd, ...a]) {
  const get = (k, kind) => db.get(k) ?? (kind === 'hash' ? new Map() : [])
  switch (cmd) {
    case 'HGET': return get(a[0], 'hash').get(a[1]) ?? null
    case 'HSET': { const h = get(a[0], 'hash'); h.set(a[1], a[2]); db.set(a[0], h); return 1 }
    case 'HGETALL': return [...get(a[0], 'hash')].flat()
    case 'HLEN': return get(a[0], 'hash').size
    case 'LPUSH': { const l = get(a[0]); l.unshift(a[1]); db.set(a[0], l); return l.length }
    case 'LTRIM': { const l = get(a[0]); db.set(a[0], l.slice(Number(a[1]), Number(a[2]) + 1)); return 'OK' }
    case 'LRANGE': { const l = get(a[0]); const end = Number(a[2]); return l.slice(Number(a[1]), end < 0 ? undefined : end + 1) }
    case 'GET': return db.get(a[0]) ?? null
    default: return null
  }
}
globalThis.fetch = async (url, init = {}) => {
  url = String(url)
  if (url === 'https://store.test/pipeline') {
    const cmds = JSON.parse(init.body)
    return new Response(JSON.stringify(cmds.map((c) => ({ result: run(c) }))), { status: 200 })
  }
  if (url.startsWith('https://ntfy.sh/')) { pushes.push({ title: init.headers?.Title, body: init.body }); return new Response('ok') }
  return new Response('not here', { status: 404 })
}

const S = await import('../../api/_status.js')

beforeEach(() => { db = new Map(); pushes = [] })

/* ---------- calling the handler like Vercel does ---------- */
async function call({ method = 'POST', auth, query = '', body } = {}) {
  const req = {
    method, url: `/api/analytics/history?section=status${query}`,
    headers: auth ? { authorization: `Bearer ${auth}` } : {},
    body,
  }
  let status = 0, json = null
  const res = { setHeader() {}, status(s) { status = s; return this }, json(j) { json = j; return this } }
  await S.statusHandler(req, res)
  return { status, json }
}
const MUSE = process.env.WCE_MUSE_KEY
const MAIN = process.env.WCE_STATUS_KEY
const post = (job, extra = {}) => ({ job, state: 'success', kind: 'post', url: 'https://www.instagram.com/p/ABC123/', ...extra })
const snap = (job, metrics) => ({ job, state: 'success', kind: 'snapshot', metrics })
const jobOf = async (id, now) => (await S.readJobs(now)).jobs.find((j) => j.id === id)

/* ---------- the key ---------- */

test('the Muse key can post a check-in for its jobs', async () => {
  const r = await call({ auth: MUSE, body: post('muse-instagram') })
  assert.equal(r.status, 200, JSON.stringify(r.json))
  assert.equal(r.json.ok, true)
  const j = await jobOf('muse-instagram')
  assert.equal(j.status, 'ok')
  assert.equal(j.lastPost.url, 'https://www.instagram.com/p/ABC123/')
})

test('the Muse key cannot read the feed', async () => {
  for (const part of ['jobs', 'reach', 'll']) {
    const r = await call({ method: 'GET', auth: MUSE, query: `&part=${part}` })
    assert.equal(r.status, 403)
  }
})

test('the Muse key in the address is not accepted', async () => {
  const r = await call({ method: 'GET', query: `&part=jobs&key=${MUSE}` })
  assert.equal(r.status, 401)
  const w = await call({ query: `&key=${MUSE}`, body: post('muse-instagram') })
  assert.equal(w.status, 401)
})

test('the Muse key cannot check in for any other job', async () => {
  for (const job of ['basketball-savant', 'site-watch', 'made-up-job']) {
    const r = await call({ auth: MUSE, body: { job, state: 'failure', detail: 'x' } })
    assert.equal(r.status, 403, job)
  }
  assert.equal(db.get('wce:status:events'), undefined, 'nothing written')
})

test('a wrong key is refused', async () => {
  const r = await call({ auth: 'wcm_' + 'c'.repeat(48), body: post('muse-instagram') })
  assert.equal(r.status, 401)
})

test('the main key still works as before, and its Muse check-ins get Muse\'s checks', async () => {
  const g = await call({ method: 'GET', auth: MAIN, query: '&part=jobs' })
  assert.equal(g.status, 200)
  const ok = await call({ auth: MAIN, body: { job: 'news', state: 'success', source: 'mac' } })
  assert.equal(ok.status, 200)
  const bad = await call({ auth: MAIN, body: { job: 'muse-threads', state: 'success' } })
  assert.equal(bad.status, 400)
  assert.match(bad.json.error, /kind/)
})

test('with no Muse key set, the Muse key does nothing', async () => {
  const saved = process.env.WCE_MUSE_KEY
  delete process.env.WCE_MUSE_KEY
  try {
    const r = await call({ auth: saved, body: post('muse-instagram') })
    assert.equal(r.status, 401)
  } finally { process.env.WCE_MUSE_KEY = saved }
})

/* ---------- what Muse sends ---------- */

test('post check-ins are validated and say what was wrong', async () => {
  const cases = [
    [{ job: 'muse-instagram', state: 'success', kind: 'post' }, /needs its url/],
    [post('muse-instagram', { url: 'http://www.instagram.com/p/x' }), /https link on instagram\.com/],
    [post('muse-instagram', { url: 'https://evil.example/p/x' }), /instagram\.com/],
    [post('muse-threads', { url: 'https://www.instagram.com/p/x' }), /threads\.com or threads\.net/],
    [post('muse-instagram', { url: 'not a link' }), /not a link/],
    [{ job: 'muse-facebook', state: 'failure', kind: 'post' }, /detail saying why/],
    [post('muse-instagram', { state: 'start' }), /success or failure/],
    [post('muse-instagram', { t: '2026-11-01T00:00:00Z' }), /backfilling/],
    [{ job: 'muse-instagram', state: 'success', kind: 'story' }, /post or snapshot/],
  ]
  for (const [body, re] of cases) {
    const r = await call({ auth: MUSE, body })
    assert.equal(r.status, 400, JSON.stringify(body))
    assert.match(r.json.error, re)
  }
})

test('every platform accepts its own links', async () => {
  for (const [job, url] of [
    ['muse-instagram', 'https://instagram.com/reel/XYZ/'],
    ['muse-threads', 'https://www.threads.com/@wcehoops/post/ABC'],
    ['muse-threads', 'https://www.threads.net/@wcehoops/post/ABC'],
    ['muse-facebook', 'https://www.facebook.com/wcehoops/posts/123'],
    ['muse-facebook', 'https://fb.watch/abc/'],
  ]) {
    const r = await call({ auth: MUSE, body: post(job, { url }) })
    assert.equal(r.status, 200, `${job} ${url}: ${JSON.stringify(r.json)}`)
  }
})

test('an oversized body is refused', async () => {
  const r = await call({ auth: MUSE, body: post('muse-instagram', { detail: 'x'.repeat(5000) }) })
  assert.equal(r.status, 413)
})

test('a failed post goes red, pushes once, and a good post recovers it', async () => {
  const fail = { job: 'muse-facebook', state: 'failure', kind: 'post', detail: 'Facebook rejected the video: too long' }
  await call({ auth: MUSE, body: fail })
  await call({ auth: MUSE, body: fail })
  assert.equal((await jobOf('muse-facebook')).status, 'failed')
  assert.equal(pushes.length, 1, 'one push for a streak')
  assert.match(pushes[0].title, /Facebook \(Muse\) failed/)
  await call({ auth: MUSE, body: post('muse-facebook', { url: 'https://www.facebook.com/wcehoops/posts/1' }) })
  assert.equal((await jobOf('muse-facebook')).status, 'ok')
  assert.equal(pushes.length, 2)
  assert.match(pushes[1].title, /is back/)
})

/* ---------- the numbers ---------- */

test('a snapshot stores the numbers, drops unknown fields and says which', async () => {
  const r = await call({ auth: MUSE, body: snap('muse-instagram', { followers: '1,240', reach_24h: 5300, views_24h: null, mood: 'great' }) })
  assert.equal(r.status, 200, JSON.stringify(r.json))
  assert.deepEqual(r.json.dropped, ['mood'])
  const social = await S.readSocial()
  assert.equal(social.connected, true)
  assert.deepEqual(social.platforms.instagram.metrics, { followers: 1240, reach_24h: 5300, views_24h: null })
  const j = await jobOf('muse-instagram')
  assert.equal(j.status, 'ok')
  assert.ok(j.lastSnap)
})

test('a snapshot with bad or no numbers is refused', async () => {
  for (const metrics of [undefined, [], {}, { followers: null }, { followers: -3 }, { followers: 'lots' }, { mood: 1 }]) {
    const r = await call({ auth: MUSE, body: snap('muse-threads', metrics) })
    assert.equal(r.status, 400, JSON.stringify(metrics))
  }
  assert.equal((await S.readSocial()).connected, false)
})

test('a good snapshot keeps a red light red (until a post goes through) and doesn\'t push', async () => {
  await call({ auth: MUSE, body: { job: 'muse-threads', state: 'failure', kind: 'post', detail: 'Threads was down' } })
  assert.equal(pushes.length, 1)
  await call({ auth: MUSE, body: snap('muse-threads', { followers: 300 }) })
  const j = await jobOf('muse-threads')
  assert.equal(j.status, 'failed')
  assert.equal(pushes.length, 1, 'no "is back" from numbers alone')
})

test('a failed snapshot goes red with the reason', async () => {
  const r = await call({ auth: MUSE, body: { job: 'muse-threads', state: 'failure', kind: 'snapshot', detail: 'insights not available' } })
  assert.equal(r.status, 200)
  const j = await jobOf('muse-threads')
  assert.equal(j.status, 'failed')
  assert.match(j.failDetail, /Couldn't read the numbers: insights not available/)
})

test('the week\'s change is worked out from the snapshot about 7 days back', async () => {
  const DAY = 86400000
  const now = Date.parse('2026-11-23T23:00:00Z')
  for (let i = 9; i >= 0; i--) {
    const r = await S.museCheckIn(snap('muse-instagram', { followers: 1000 + (9 - i) * 10, reach_24h: 100 }), now - i * DAY)
    assert.equal(r.status, 200)
  }
  // two the same day: the later one counts
  await S.museCheckIn(snap('muse-instagram', { followers: 1095 }), now + 1000)
  const p = (await S.readSocial(now + 2000)).platforms.instagram
  assert.equal(p.metrics.followers, 1095)
  assert.equal(p.since, '2026-11-16')
  assert.equal(p.change7.followers, 1095 - 1020)
  assert.equal(p.change7.reach_24h, undefined, 'missing metric has no change')
  assert.equal(p.followers.length, 10)
  assert.equal(p.followers.at(-1).n, 1095)
  // and it reaches the reach answer
  const reach = await S.readReach(now + 2000)
  assert.equal(reach.social.platforms.instagram.metrics.followers, 1095)
})

/* ---------- staleness ---------- */

test('no Muse check-in of either kind for 26 hours turns the light late', async () => {
  const HOUR = 3600000
  const t0 = Date.parse('2026-11-20T23:00:00Z')
  await S.museCheckIn(snap('muse-facebook', { followers: 50 }), t0)
  assert.equal((await jobOf('muse-facebook', t0 + 25 * HOUR)).status, 'ok')
  assert.equal((await jobOf('muse-facebook', t0 + 27 * HOUR)).status, 'late')
  const j = await jobOf('muse-facebook', t0 + 27 * HOUR)
  assert.equal(j.next, null, 'no cron, no next run')
})

test('before Muse ever checks in, its lights wait (not red)', async () => {
  const feed = await S.readJobs()
  for (const id of S.MUSE_JOBS) assert.equal(feed.jobs.find((j) => j.id === id).status, 'waiting')
  assert.equal(feed.counts.failed || 0, 0)
})

// B256 (Dec 2026): dataroom-health.yml failed four times in a week and only GitHub's own email said so. It and
// sparse-checkout-check.yml checked in nowhere, and nothing noticed that they didn't.
test('every workflow has a light: an entry in JOBS, and a check-in from its own file (B256)', async () => {
  const { readFileSync, readdirSync } = await import('node:fs')
  const dir = new URL('../../.github/workflows/', import.meta.url)
  for (const f of readdirSync(dir).filter((x) => x.endsWith('.yml'))) {
    const mine = S.JOBS.filter((j) => j.workflow === f)
    assert.ok(mine.length, `${f} has no entry in JOBS (api/_status.js), so nothing shows when it fails or stops running`)
    const src = readFileSync(new URL(f, dir), 'utf8')
    for (const [, id] of src.matchAll(/control-room\.sh ([a-z0-9-]+)/g)) assert.ok(S.JOBS.some((j) => j.id === id), `${f} checks in as ${id}, which is not in JOBS`)
  }
  for (const id of ['dataroom-health', 'sparse-checkout-check']) {
    const src = readFileSync(new URL(`${id}.yml`, dir), 'utf8')
    assert.match(src, new RegExp(`control-room\\.sh ${id} start`))
    assert.match(src, new RegExp(`control-room\\.sh ${id} "\\$`), `${id} says how it ended`)
    assert.match(src, /id-token: write/, `${id} can prove who it is`)
    const crons = [...src.matchAll(/^\s+- cron: '([^']+)'/gm)].map((m) => m[1])
    assert.deepEqual(S.JOBS.find((j) => j.id === id).cron, crons, `${id}: JOBS names its own schedule`)
  }
})

test('the Data Room health light allows GitHub\'s real lateness and still catches a skipped day (B256)', async () => {
  const HOUR = 3600000, t0 = Date.parse('2026-12-01T04:45:20Z')
  await S.checkIn({ job: 'dataroom-health', state: 'success' }, t0)
  assert.equal((await jobOf('dataroom-health', t0 + 31.8 * HOUR)).status, 'ok', 'the longest gap measured, Nov 24 to Dec 21')
  assert.equal((await jobOf('dataroom-health', t0 + 48 * HOUR)).status, 'late', 'a day with no run at all')
  await S.checkIn({ job: 'sparse-checkout-check', state: 'success' }, t0)
  assert.equal((await jobOf('sparse-checkout-check', t0 + 400 * HOUR)).status, 'ok', 'it runs when code changes; no change is not late')
})

test('a season-only job is not late while its season is over, and is late if the new season never starts (B353)', async () => {
  const HOUR = 3600000, DAY = 24 * HOUR
  const last = Date.parse('2027-01-31T10:40:00Z')               // the season's last morning
  const first = Date.parse('2027-08-01T10:07:00Z')              // the next one the schedule names
  for (const id of ['college-football-savant', 'college-football-savant-freshness', 'dataroom-cfb']) {
    await S.checkIn({ job: id, state: 'success' }, last)
    assert.equal((await jobOf(id, last + 2 * DAY + 12 * HOUR)).status, 'ok', `${id} once the schedule has stopped`)
    assert.equal((await jobOf(id, last + 40 * DAY)).status, 'ok', `${id} in March`)
    assert.equal((await jobOf(id, first - HOUR * 6)).status, 'ok', `${id} the night before the season`)
    assert.equal((await jobOf(id, first + 12 * HOUR)).status, 'ok', `${id} on the first day, with GitHub's usual lateness`)
    assert.equal((await jobOf(id, first + 44 * HOUR)).status, 'late', `${id} when the season's first run never came`)
    // in season nothing changes: 30 hours without a word is late
    const mid = Date.parse('2027-10-05T11:00:00Z')
    await S.checkIn({ job: id, state: 'success' }, mid)
    assert.equal((await jobOf(id, mid + 29 * HOUR)).status, 'ok', `${id} in October`)
    assert.equal((await jobOf(id, mid + 31 * HOUR)).status, 'late', `${id} silent in October`)
  }
  // Only CFB's jobs rest: every other schedule's runs are closer together than its own limit, so its light works as before.
  const from = Date.parse('2026-12-01T00:00:00Z'), resting = []
  for (const j of S.JOBS.filter((x) => x.cron.length && x.maxAgeH && x.maxAgeH < 24 * 300)) {
    const runs = S.firings(j.cron, j.tz, from, from + 366 * DAY, 1e6)
    if (runs.some((t, i) => i && t - runs[i - 1] > j.maxAgeH * HOUR)) resting.push(j.id)
  }
  assert.deepEqual(resting, ['college-football-savant', 'college-football-savant-freshness'])
})

/* ---------- the map ---------- */

test('the map and timeline show all three Muse lights', async () => {
  const D = await import('../../public/control/draw.js')
  for (const id of S.MUSE_JOBS) {
    assert.ok(D.MAP_JOB_IDS.includes(id), `${id} on the map`)
    assert.ok(D.TIMELINE_ORDER.includes(id), `${id} on the timeline`)
    assert.ok(D.lanePath(`reach:${id}`), `${id} has a wire`)
  }
  // every job in the feed has a light (a job left off the map once hid a red light)
  for (const j of S.JOBS) assert.ok(D.TIMELINE_ORDER.includes(j.id), `${j.id} on the timeline`)
  await call({ auth: MUSE, body: post('muse-instagram') })
  await call({ auth: MUSE, body: snap('muse-instagram', { followers: 1240 }) })
  const feed = await S.readJobs()
  const reach = { social: await S.readSocial() }
  const svg = D.drawMap(feed, reach, [], Date.now(), null)
  assert.match(svg, /data-id="muse-instagram"/)
  assert.match(svg, /1,240 followers/)
  assert.match(svg, /posted just now/)
  assert.match(svg, /POSTED BY MUSE/)
  // nothing overlaps in the reach column
  const boxes = [...D.REACH, ...D.SOCIAL].sort((a, b) => a.y - b.y)
  for (let i = 1; i < boxes.length; i++) assert.ok(boxes[i].y >= boxes[i - 1].y + boxes[i - 1].h, `${boxes[i].id} overlaps ${boxes[i - 1].id}`)
  assert.ok(boxes.at(-1).y + boxes.at(-1).h < 740, 'clear of the checks band')
})

test('GM Savant\'s five jobs share one box: worst light, wires for the refresh, a card that lists all five', async () => {
  const D = await import('../../public/control/draw.js')
  const five = ['gm-savant', 'gm-mac-pull', 'gm-front-office', 'gm-savant-freshness', 'gm-savant-refit']
  assert.deepEqual(D.GROUPS['gm-group'], five)
  for (const id of five) {
    assert.ok(S.JOBS.some((j) => j.id === id), `${id} is a feed job`)
    assert.ok(D.MAP_JOB_IDS.includes(id), `${id} lights the map`)
    assert.equal(D.boxOf(id), 'gm-group')
  }
  assert.ok(D.lanePath('in:gm-savant') && D.lanePath('out:gm-savant'), 'the refresh travels the wires')
  // nothing overlaps in the engines column, and it stays inside its group box and above the checks band
  const eng = [...D.ENGINES].sort((a, b) => a.y - b.y)
  for (let i = 1; i < eng.length; i++) assert.ok(eng[i].y >= eng[i - 1].y + eng[i - 1].h, `${eng[i].id} overlaps ${eng[i - 1].id}`)
  assert.ok(eng.at(-1).y + eng.at(-1).h < Math.min(...D.WATCHERS.map((w) => w.y)) - 40, 'engines clear the checks band')
  assert.ok(Math.max(...D.WATCHERS.map((w) => w.y + w.h)) < D.MAP_H - 30, 'checks clear the legend')
  const job = (id, status) => ({ id, name: id, lane: 'github', status, last: null, next: null, since: null })
  const feed = { now: Date.now(), jobs: [job('gm-savant', 'ok'), job('gm-mac-pull', 'failed'), job('gm-front-office', 'ok'), job('gm-savant-freshness', 'ok'), job('gm-savant-refit', 'late')], events: [], upcoming: [], deploys: {}, counts: {} }
  const jobs = new Map(feed.jobs.map((j) => [j.id, j]))
  assert.equal(D.groupStatus('gm-group', jobs), 'failed')
  const svg = D.drawMap(feed, null, [], feed.now, null)
  assert.match(svg, /data-id="gm-group"/)
  assert.match(svg, />GM Savant</)
  assert.match(svg, /1 of 5 jobs red/)
  jobs.get('gm-mac-pull').status = 'ok'
  assert.equal(D.groupStatus('gm-group', jobs), 'late')
  assert.match(D.drawMap({ ...feed, jobs: [...jobs.values()] }, null, [], feed.now, null), /1 of 5 jobs late/)
  for (const id of five) assert.doesNotMatch(svg, new RegExp(`data-id="${id}"`), `${id} has no box of its own`)
})

test('a warning is amber, pushes nothing, and clears a red; a red pushes once', async () => {
  const at = (state, detail) => S.checkIn({ job: 'contracts-complete', state, detail, source: 'mac' })
  const view = async () => (await S.readJobs()).jobs.find((j) => j.id === 'contracts-complete')
  const r = await at('warning', '1 team incomplete: ORL (Kevin Porter Jr. 1d)')
  assert.equal(r.status, 200)
  assert.equal(r.json.known, true)
  assert.equal((await view()).status, 'warn')
  assert.equal(pushes.length, 0)
  await at('failure', '1 team incomplete: ORL (Kevin Porter Jr. 3d)'); await at('failure', '4d')
  assert.equal((await view()).status, 'failed')
  assert.equal(pushes.length, 1)
  await at('warning', '1 team incomplete: CHI (x 0d)')
  assert.deepEqual([(await view()).status, (await view()).streak], ['warn', 0])
  await at('success', 'every team is complete')
  assert.equal((await view()).status, 'ok')
})

test('the amber light is drawn: a color, a label, a place on the map and in the summary', async () => {
  const D = await import('../../public/control/draw.js')
  assert.match(D.STATUS_COLOR.warn, /^#/)
  assert.ok(D.MAP_JOB_IDS.includes('contracts-complete') && D.TIMELINE_ORDER.includes('contracts-complete'))
  assert.equal(D.summary({ now: 0, jobs: [{ status: 'warn' }, { status: 'ok' }], events: [], upcoming: [], deploys: {}, counts: {} }).worst, 'warn')
})

test('a run that waits for its next time keeps the light from going late and changes nothing else', async () => {
  const H = 3600e3, t0 = Date.now()
  const at = (state, t, detail) => S.checkIn({ job: 'contracts-refresh', state, detail, source: 'mac' }, t)
  const view = async (t) => (await S.readJobs(t)).jobs.find((j) => j.id === 'contracts-refresh')
  await at('waiting', t0 - 50 * H, 'missed a run')                                       // nothing on record yet: nothing to keep
  assert.equal((await view(t0)).status, 'waiting')
  await at('success', t0 - 40 * H, 'ran clean')
  assert.equal((await view(t0)).status, 'late', 'forty hours without a word')
  await at('waiting', t0 - 2 * H, 'missed Dec 2 22:40; waiting for Dec 3 22:40')
  const v = await view(t0)
  assert.deepEqual([v.status, v.last.state, v.last.t, v.lastOk], ['ok', 'success', t0 - 40 * H, t0 - 40 * H])
  assert.equal((await view(t0 + 29 * H)).status, 'late', 'and it goes late again if the run never comes')
  await at('failure', t0 - H, 'it broke')
  const n = pushes.length
  await at('waiting', t0, 'waiting')
  assert.deepEqual([(await view(t0)).status, pushes.length], ['failed', n], 'a red stands, and waiting pushes nothing')
})

/* ---------- the built scripts are the sources' (B93) ---------- */

// Every string, template text and number in a script, comments left out: a small tokenizer (regex literals skipped,
// template literals followed into their ${...} and back). tsc keeps all three as written (it drops the types, and
// writes 20_000 as 20000), so a faithful build has none its source lacks.
function literals(src) {
  const m = new Map()
  const add = (k) => m.set(k, (m.get(k) || 0) + 1)
  const stack = []                     // 'tmpl' or a { depth } for a ${...} inside one
  let i = 0, prev = '('                // the last code character that decides whether a / starts a regex
  const inTmpl = () => stack.length && stack[stack.length - 1] === 'tmpl'
  while (i < src.length) {
    if (inTmpl()) {
      let t = ''
      while (i < src.length && src[i] !== '`' && !(src[i] === '$' && src[i + 1] === '{')) {
        if (src[i] === '\\') { t += src[i] + src[i + 1]; i += 2 } else t += src[i++]
      }
      if (t) add(`'${t}'`)
      if (src[i] === '`') { stack.pop(); i++; prev = ')' } else { stack.push({ depth: 0 }); i += 2; prev = '(' }
      continue
    }
    const c = src[i], n = src[i + 1]
    if (c === '/' && n === '/') { while (i < src.length && src[i] !== '\n') i++; continue }
    if (c === '/' && n === '*') {                                  // (an unclosed one ends the script: review of Dec 10)
      const end = src.indexOf('*/', i + 2)
      if (end < 0) break
      i = end + 2
      continue
    }
    if ((c === '+' || c === '-') && n === c) { prev = ')'; i += 2; continue }   // i++ / 2 is a division
    if (c === '/' && /[(,=:[!&|?{};+\-*%<>~^]/.test(prev)) {        // a regex literal
      i++
      let cls = false
      while (i < src.length && (src[i] !== '/' || cls)) { if (src[i] === '\\') i++; else if (src[i] === '[') cls = true; else if (src[i] === ']') cls = false; i++ }
      i++
      while (/[a-z]/.test(src[i] || '')) i++
      prev = ')'
      continue
    }
    if (c === "'" || c === '"') {
      let t = ''
      i++
      while (i < src.length && src[i] !== c) { if (src[i] === '\\') { t += src[i] + src[i + 1]; i += 2 } else t += src[i++] }
      i++
      add(`'${t}'`)
      prev = ')'
      continue
    }
    if (c === '`') { stack.push('tmpl'); i++; continue }
    if (/\d/.test(c) && !/[\w$.]/.test(src[i - 1] || '')) {
      const num = src.slice(i).match(/^(?:0[xXoObB][\da-fA-F_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)n?/)[0]
      add(`#${num.replaceAll('_', '')}`)
      i += num.length
      prev = ')'
      continue
    }
    if (c === '{' && stack.length) stack[stack.length - 1].depth++
    if (c === '}' && stack.length) {
      const top = stack[stack.length - 1]
      if (top.depth === 0) { stack.pop(); i++; continue } else top.depth--
    }
    if (!/\s/.test(c)) prev = /[\w$]/.test(c) ? (/^(return|typeof|case|in|of|void|delete|throw)$/.test(src.slice(Math.max(0, i - 6), i + 1).match(/[\w$]+$/)?.[0] || '') ? '(' : ')') : c
    i++
  }
  return m
}

// (built, source) -> what the built script has that its source lacks, and the job ids the source names that the build
// lacks (a source edited and never rebuilt)
function drift(ts, js, jobIds) {
  const src = literals(ts), built = literals(js)
  const extra = [...built].filter(([k, n]) => (src.get(k) || 0) < n).map(([k]) => k)
  const stale = jobIds.filter((id) => src.has(`'${id}'`) && !built.has(`'${id}'`))
  return { extra, stale }
}

// B93 (Dec 2026): two chips, "Mac vs cloud copies" and "Data Room = main", were added to public/control/draw.js by hand
// (dbcdf35dc5) and never to tools/control-room/draw.ts, so the next `bash tools/control-room/build.sh` would have taken
// both lights off the map. (#125, open, does the same with 'wce-ssd-backup'.)
test('the built Control Room scripts are their sources: no hand edit, no unbuilt edit (B93)', async () => {
  const { readFileSync } = await import('node:fs')
  const ids = S.JOBS.map((j) => j.id)
  const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
  for (const f of ['draw', 'page']) {
    const d = drift(read(`./${f}.ts`), read(`../../public/control/${f}.js`), ids)
    assert.deepEqual(d, { extra: [], stale: [] }, `public/control/${f}.js and tools/control-room/${f}.ts differ: edit the .ts and run tools/control-room/build.sh`)
  }
  // the detector itself, on the shapes it is for
  const ts = read('./draw.ts'), js = read('../../public/control/draw.js')
  const chip = "['bug-checks', 'Bug checks']"
  assert.ok(js.includes(chip) && ts.includes(chip))
  assert.deepEqual(drift(ts, js.replace(chip, `${chip}, ['wce-ssd-backup', 'SSD backup']`), ids).extra, ["'wce-ssd-backup'", "'SSD backup'"], 'a chip added to the build by hand')
  assert.deepEqual(drift(ts.replace(chip, `${chip}, ['wce-ssd-backup', 'SSD backup']`), js, [...ids, 'wce-ssd-backup']).stale, ['wce-ssd-backup'], 'a chip added to the source, never built')
  const band = "CHECKS · THEY WATCH, THEY DON'T PUBLISH"
  assert.ok(js.includes(band))
  assert.notDeepEqual(drift(ts, js.replace(band, 'CHECKS'), ids).extra, [], 'template text edited in the build (review of Dec 10)')
  assert.ok(js.includes('export const MAP_H = 1056;'))
  assert.deepEqual(drift(ts, js.replace('export const MAP_H = 1056;', 'export const MAP_H = 1056; // was 976'), ids).extra, [], 'a comment is not a literal')
  // the tokenizer's edges (review of Dec 10): an unclosed comment ends, a division after ++ is not a regex, an
  // exponent is part of its number
  assert.deepEqual([...literals("const a = 'x' /* never closed").keys()], ["'x'"])
  assert.deepEqual([...literals("i++ / 2; const s = 'kept'; j-- / 3").keys()], ['#2', "'kept'", '#3'])
  assert.deepEqual(drift('const d = 864e5', 'const d = 864e6', ids).extra, ['#864e6'])
  assert.deepEqual([...literals('const re = /a\\/b[/]c/g, t = `x${`y${1}`}z`').keys()], ["'x'", "'y'", '#1', "'z'"])
})
