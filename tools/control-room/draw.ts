// The Control Room's drawings: the data-flow map and the timeline, as SVG text the panel hands
// to an Svg element (desktop and mobile draw it in a sandboxed frame where SMIL animation runs).
// Pure functions of the feed: no engine calls here, so the tests can draw them directly.

import type { Deploy, Feed, FeedEvent, Job, JobStatus, Pulse, Reach, SocialPlatform } from './types'

/* ------------------------------------------------------------------ *
 * Brand and status colors
 * ------------------------------------------------------------------ */

export const C = {
  bg: '#0B1626', panel: '#12233A', group: '#0F1E33', wire: '#284263', wireDim: '#1D3150',
  navy: '#22395A', gold: '#C2A263', goldSoft: '#8C7748', cream: '#ECEBE8', dim: '#8B9BB2', faint: '#5C6E86',
  red: '#BC3A2C',
}

export const STATUS_COLOR: Record<JobStatus | 'deploy-ok' | 'deploy-error' | 'deploy-building', string> = {
  ok: '#4FBF8A', running: '#5AB0FF', failed: '#F0583F', warn: '#E8A33A', late: '#E8A33A', stalled: '#E8A33A',
  waiting: '#5C6E86', manual: '#5C6E86', cancelled: '#9AA6B8',
  'deploy-ok': '#4FBF8A', 'deploy-error': '#F0583F', 'deploy-building': '#5AB0FF',
}

export const STATUS_WORD: Record<JobStatus, string> = {
  ok: 'green', running: 'running', failed: 'failed', warn: 'needs a look', late: 'late', stalled: 'stalled',
  waiting: 'waiting for its first check-in', manual: 'by hand only', cancelled: 'cancelled',
}

/* ------------------------------------------------------------------ *
 * Time, in Eastern (US rules), without Intl: the hooks environment may not carry it
 * ------------------------------------------------------------------ */

const HOUR = 3600 * 1000
const DAY = 24 * HOUR

function nthSunday(y: number, month: number, n: number): number {
  const first = new Date(Date.UTC(y, month, 1)).getUTCDay()
  return 1 + ((7 - first) % 7) + 7 * (n - 1)
}

export function eastern(t: number) {
  const y = new Date(t).getUTCFullYear()
  const start = Date.UTC(y, 2, nthSunday(y, 2, 2), 7) // 2am EST, second Sunday of March
  const end = Date.UTC(y, 10, nthSunday(y, 10, 1), 6) // 2am EDT, first Sunday of November
  const l = new Date(t + (t >= start && t < end ? -4 : -5) * HOUR)
  return { h: l.getUTCHours(), m: l.getUTCMinutes(), dow: l.getUTCDay(), date: l.getUTCDate(), mon: l.getUTCMonth(), dayKey: Math.floor((t + (t >= start && t < end ? -4 : -5) * HOUR) / DAY) }
}

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function clock(t: number): string {
  const e = eastern(t)
  const h12 = e.h % 12 === 0 ? 12 : e.h % 12
  return `${h12}:${String(e.m).padStart(2, '0')}${e.h < 12 ? 'am' : 'pm'}`
}

// "6:35am", "yesterday 11:30pm", "Thu 7:17am", "Oct 28"
export function when(t: number, now: number): string {
  const a = eastern(t), b = eastern(now)
  const days = b.dayKey - a.dayKey
  if (days === 0) return clock(t)
  if (days === 1) return `yesterday ${clock(t)}`
  if (days === -1) return `tomorrow ${clock(t)}`
  if (Math.abs(days) < 7) return `${DOW[a.dow]} ${clock(t)}`
  return `${MON[a.mon]} ${a.date}`
}

export function ago(t: number, now: number): string {
  const s = Math.max(0, Math.round((now - t) / 1000))
  if (s < 60) return 'just now'
  const m = Math.round(s / 60)
  if (m < 60) return `${m}m ago`
  const h = Math.round(m / 60)
  if (h < 36) return `${h}h ago`
  return `${Math.round(h / 24)}d ago`
}

export function until(t: number, now: number): string {
  const m = Math.round((t - now) / 60000)
  if (m <= 0) return 'due now'
  if (m < 60) return `in ${m}m`
  if (m < 12 * 60) return `in ${Math.round(m / 6) / 10}h`
  return when(t, now)
}

export function span(ms: number | null | undefined): string {
  if (ms == null) return ''
  const s = Math.round(ms / 1000)
  if (s < 90) return `${s}s`
  const m = Math.round(s / 60)
  return m < 90 ? `${m} min` : `${Math.round(m / 6) / 10} hr`
}

export const num = (n: number | undefined | null): string =>
  n == null ? '–' : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',')

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const cut = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + '…' : s)

/* ------------------------------------------------------------------ *
 * The map: where everything sits
 * ------------------------------------------------------------------ */

type Box = { id: string; x: number; y: number; w: number; h: number; label: string }

const TOP = 24 // room for the title band
const node = (id: string, x: number, cy: number, w: number, h: number, label: string): Box =>
  ({ id, x, y: cy + TOP - h / 2, w, h, label })

const SRC_X = 24, SRC_W = 150, ENG_X = 268, ENG_W = 208, SITE_X = 560, SITE_W = 176, REACH_X = 822, REACH_W = 156

export const SOURCES: Box[] = [
  node('src-nba', SRC_X, 82, SRC_W, 32, 'stats.nba.com'),
  node('src-feeds', SRC_X, 138, SRC_W, 32, 'News feeds'),
  node('src-euroleague', SRC_X, 222, SRC_W, 32, 'EuroLeague API'),
  node('src-espn', SRC_X, 430, SRC_W, 32, 'ESPN'),
  node('src-nflverse', SRC_X, 542, SRC_W, 32, 'nflverse'),
  node('src-sleeper', SRC_X, 598, SRC_W, 32, 'Sleeper'),
  node('src-ufc', SRC_X, 654, SRC_W, 32, 'UFCStats'),
]

// A box that stands for several jobs: its light is the worst of theirs, and clicking it opens a card
// listing every one (each opens its own card). The first job is the one that moves data (its lights travel the wires).
export const GROUPS: Record<string, string[]> = { 'gm-group': ['gm-savant', 'gm-mac-pull', 'gm-front-office', 'gm-savant-freshness', 'gm-savant-refit'] }

// The engines: one node per job that moves data (or per group of jobs). `from` names its sources.
export const ENGINES: (Box & { from: string[]; pushes: boolean })[] = [
  { ...node('basketball-tracking', ENG_X, 82, ENG_W, 46, 'NBA tracking upload'), from: ['src-nba'], pushes: false },
  { ...node('news', ENG_X, 138, ENG_W, 46, 'News feed'), from: ['src-feeds'], pushes: true },
  { ...node('international-savant', ENG_X, 228, ENG_W, 22, 'International Savant'), from: ['src-euroleague'], pushes: true },
  { ...node('basketball-savant', ENG_X, 262, ENG_W, 46, 'NBA Savant'), from: ['src-espn'], pushes: true },
  { ...node('basketball-history', ENG_X, 318, ENG_W, 46, 'History additions'), from: [], pushes: true },
  { ...node('gm-group', ENG_X, 374, ENG_W, 46, 'GM Savant'), from: ['src-espn'], pushes: true },
  { ...node('college-savant', ENG_X, 430, ENG_W, 46, 'CBB Savant'), from: ['src-espn'], pushes: true },
  { ...node('college-football-savant', ENG_X, 486, ENG_W, 46, 'CFB Savant'), from: ['src-espn'], pushes: true },
  { ...node('football-savant', ENG_X, 542, ENG_W, 46, 'NFL Savant'), from: ['src-nflverse'], pushes: true },
  { ...node('football-injuries', ENG_X, 598, ENG_W, 46, 'Football injuries'), from: ['src-espn', 'src-sleeper'], pushes: true },
  { ...node('ufc-savant', ENG_X, 654, ENG_W, 46, 'UFC Savant'), from: ['src-ufc'], pushes: true },
  { ...node('weekly-snapshot', ENG_X, 710, ENG_W, 46, 'Weekly snapshot'), from: [], pushes: true },
]

// The job a group's light stands in for on the wires, and the box a job's light shows on.
export const leadJob = (id: string): string => GROUPS[id]?.[0] ?? id
export const boxOf = (job: string): string => Object.keys(GROUPS).find((g) => GROUPS[g]!.includes(job)) ?? job

// A group's status: the worst of its jobs' (red, then late, then running, then green; waiting only if all wait).
const RANK: JobStatus[] = ['failed', 'stalled', 'warn', 'late', 'running', 'ok', 'manual', 'cancelled', 'waiting']
export function groupStatus(id: string, jobs: Map<string, Job>): JobStatus {
  const st = (GROUPS[id] || [id]).map((j) => jobs.get(j)?.status).filter(Boolean) as JobStatus[]
  return st.length ? RANK.find((r) => st.includes(r))! : 'waiting'
}

// The Mac's smaller jobs: the private raw archives (nothing they do reaches the site, except the college
// basketball pull's rescue push when the cloud is blocked from ESPN), and the Contract tab's refresh, a
// Basketball-Reference lane the cloud is refused (it pushes the tab's files). GM Savant's pull is in its group.
export const MAC_CHIPS: Box[] = [
  node('cbb-mac-pull', ENG_X, 178, 100, 22, 'CBB pull'),
  node('cfb-mac-archive', ENG_X + 108, 178, 100, 22, 'CFB archive'),
  node('contracts-refresh', ENG_X, 203, 100, 22, 'Contracts'),
  node('contracts-complete', ENG_X + 108, 203, 100, 22, 'Payrolls'),
]

// Checks and alarms: every job that watches rather than publishes, in one band across the bottom,
// a column per sport. A green refresh with a red check under it is the case this band exists for.
const CHECK_Y = 772, CHECK_X = 40, CHECK_COL = 153, CHECK_W = 145, CHECK_H = 24
export const CHECK_COLUMNS: { head: string; chips: [string, string][] }[] = [
  { head: 'NBA + INTL', chips: [['basketball-freshness', 'Freshness alarm'], ['connector-freshness-nba', 'Connector tables'], ['dataroom-nba', 'Data Room upload'], ['international-savant-freshness', 'Intl freshness'], ['dataroom-health', 'Data Room rows'], ['teams-agree', 'Teams match']] },
  { head: 'COLLEGE HOOPS', chips: [['college-savant-freshness', 'Freshness alarm'], ['connector-freshness-cbb', 'Connector tables'], ['dataroom-cbb', 'Data Room upload'], ['cbb-copies', 'Mac vs cloud copies'], ['cbb-predictions', 'Predictions'], ['cbb-next', 'March odds, outlook']] },
  { head: 'NFL', chips: [['football-rebuild', 'Full rebuild'], ['connector-freshness-nfl', 'Connector tables'], ['dataroom-nfl', 'Data Room upload']] },
  { head: 'COLLEGE FOOTBALL', chips: [['college-football-savant-freshness', 'Freshness alarm'], ['connector-freshness-cfb', 'Connector tables'], ['dataroom-cfb', 'Data Room upload']] },
  { head: 'UFC', chips: [['ufc-savant-freshness', 'Freshness alarm'], ['ufc-upcoming', 'Upcoming cards'], ['connector-freshness-ufc', 'Connector tables'], ['dataroom-ufc', 'Data Room upload']] },
  { head: 'SITE', chips: [['site-watch', 'Site watch'], ['deploy-batch', 'Deploy batch'], ['connector-coverage', 'Coverage test'], ['dataroom-live', 'Data Room = main'], ['bug-checks', 'Bug checks'], ['sparse-checkout-check', 'Partial checkouts']] },
]
export const WATCHERS: Box[] = CHECK_COLUMNS.flatMap((c, i) =>
  c.chips.map(([id, label], r) => node(id, CHECK_X + i * CHECK_COL, CHECK_Y + 46 + r * 30, CHECK_W, CHECK_H, label)))

// Every job id that has a light on the map (page.ts uses it to decide which events flash).
// The Muse ids are written out because SOCIAL is declared further down.
export const MAP_JOB_IDS: string[] = [...ENGINES.flatMap((e) => GROUPS[e.id] ?? [e.id]), ...MAC_CHIPS.map((b) => b.id), ...WATCHERS.map((b) => b.id),
  'muse-instagram', 'muse-threads', 'muse-facebook']

export const SITE: Box[] = [
  node('deploy', SITE_X, 360, SITE_W, 56, 'Vercel deploy'),
  node('site', SITE_X, 480, SITE_W, 56, 'wcehoops.com'),
  node('store', SITE_X, 600, SITE_W, 44, 'Data store'),
]

export const REACH: (Box & { from: 'site' | 'store'; live: boolean })[] = [
  { ...node('visitors', REACH_X, 176, REACH_W, 46, 'Visitors'), from: 'site', live: true },
  { ...node('connector', REACH_X, 228, REACH_W, 46, 'AI connector'), from: 'site', live: true },
  { ...node('founding', REACH_X, 280, REACH_W, 46, 'Founding members'), from: 'store', live: true },
  { ...node('newsletter', REACH_X, 332, REACH_W, 46, 'Newsletter'), from: 'site', live: true },
  { ...node('dynasty', REACH_X, 384, REACH_W, 46, 'Dynasty ballots'), from: 'store', live: true },
  { ...node('youtube', REACH_X, 616, REACH_W, 26, 'YouTube · not yet'), from: 'site', live: false },
  { ...node('social', REACH_X, 648, REACH_W, 26, 'X · Bluesky · not yet'), from: 'site', live: false },
  { ...node('google', REACH_X, 680, REACH_W, 26, 'Google · not yet'), from: 'site', live: false },
]

// Instagram, Threads and Facebook: Muse posts there and checks in (api/_status.js museCheckIn).
// Each is a job (its light is the job's status) and shows the account's latest numbers.
const SOCIAL_Y = 470
export const SOCIAL: (Box & { platform: string })[] = [
  { ...node('muse-instagram', REACH_X, SOCIAL_Y, REACH_W, 46, 'Instagram'), platform: 'instagram' },
  { ...node('muse-threads', REACH_X, SOCIAL_Y + 52, REACH_W, 46, 'Threads'), platform: 'threads' },
  { ...node('muse-facebook', REACH_X, SOCIAL_Y + 104, REACH_W, 46, 'Facebook'), platform: 'facebook' },
]

export const MAP_W = 1000
export const MAP_H = 1056   // 976 until Dec 2026: the checks band grew two rows (six chips in SITE) and a strip for its label

const all = (): Box[] => [...SOURCES, ...ENGINES, ...MAC_CHIPS, ...WATCHERS, ...SITE, ...REACH, ...SOCIAL]
const byId = (id: string) => all().find((b) => b.id === boxOf(id))

const right = (b: Box) => ({ x: b.x + b.w, y: b.y + b.h / 2 })
const left = (b: Box) => ({ x: b.x, y: b.y + b.h / 2 })

// A wire from one box's right edge to another's left edge, as an S-curve.
function curve(a: { x: number; y: number }, b: { x: number; y: number }): string {
  const dx = Math.max(30, (b.x - a.x) / 2)
  return `C${a.x + dx},${a.y} ${b.x - dx},${b.y} ${b.x},${b.y}`
}
const wire = (from: Box, to: Box) => { const a = right(from), b = left(to); return `M${a.x},${a.y} ${curve(a, b)}` }

// The Mac's tracking upload starts an NBA Savant run: a bracket down the group's left side.
function trackingWire(): string {
  const a = byId('basketball-tracking')!, b = byId('basketball-savant')!
  const x = ENG_X - 8
  return `M${a.x},${a.y + a.h / 2 + 8} C${x},${a.y + a.h / 2 + 8} ${x},${a.y + a.h / 2 + 8} ${x},${a.y + a.h + 10} L${x},${b.y - 10} C${x},${b.y + b.h / 2 - 6} ${x},${b.y + b.h / 2 - 6} ${b.x},${b.y + b.h / 2 - 6}`
}

// Site watch sits in the checks band: up the channel between the site and reach columns, into the site.
function watchWire(): string {
  const w = byId('site-watch')!, site = byId('site')!
  const cx = w.x + w.w - 18, top = w.y, ch = site.x + site.w + 26, my = site.y + site.h / 2
  return `M${cx},${top} C${cx},${top - 24} ${ch},${top - 18} ${ch},${top - 44} L${ch},${my + 12} C${ch},${my} ${ch - 10},${my} ${site.x + site.w},${my}`
}

// Every route a light can take, by lane name.
export function lanePath(lane: string): string | null {
  const [kind, id] = lane.split(':')
  const deploy = byId('deploy')!, site = byId('site')!, store = byId('store')!
  if (kind === 'in') {
    if (id === 'basketball-savant-tracking') return trackingWire()
    const eng = ENGINES.find((e) => e.id === boxOf(id ?? ''))
    const src = eng?.from[0] ? byId(eng.from[0]) : null
    return eng && src ? wire(src, eng) : null
  }
  // The deploy sits above the site, so a publish runs into the deploy, then straight down.
  const mid = deploy.x + deploy.w / 2
  if (kind === 'out') {
    const eng = ENGINES.find((e) => e.id === boxOf(id ?? ''))
    if (!eng) return null
    const a = right(eng), d1 = left(deploy)
    return `M${a.x},${a.y} ${curve(a, d1)} L${mid},${d1.y} L${mid},${deploy.y + deploy.h} L${mid},${site.y}`
  }
  if (kind === 'deploy') return `M${mid},${deploy.y + deploy.h} L${mid},${site.y}`
  if (kind === 'watch') return watchWire()
  if (kind === 'reach') {
    const r = REACH.find((x) => x.id === id)
    if (r) return wire(r.from === 'store' ? store : site, r)
    const so = SOCIAL.find((x) => x.id === id)
    return so ? wire(site, so) : null
  }
  return null
}

const LANE_SECONDS: Record<string, number> = { in: 1.9, out: 3.2, deploy: 1.5, watch: 1.2, reach: 1.7, burst: 1.8, blip: 1.4 }
export const laneSeconds = (lane: string) => LANE_SECONDS[lane.split(':')[0] ?? ''] ?? 2

/* ------------------------------------------------------------------ *
 * Drawing pieces
 * ------------------------------------------------------------------ */

function glow(cx: number, cy: number, color: string, dur = 1.6, r0 = 5, r1 = 13): string {
  return `<circle cx="${cx}" cy="${cy}" r="${r0}" fill="none" stroke="${color}" stroke-width="2"><animate attributeName="r" values="${r0};${r1}" dur="${dur}s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.9;0" dur="${dur}s" repeatCount="indefinite"/></circle>`
}

function nodeBox(b: Box, opts: { color?: string; status?: string; sub?: string; sub2?: string; selected?: boolean; dim?: boolean; small?: boolean; title?: string }): string {
  const color = opts.color || C.faint
  const stroke = opts.selected ? C.gold : opts.status === 'failed' ? STATUS_COLOR.failed : opts.dim ? C.wireDim : C.wire
  const sw = opts.selected ? 2 : opts.status === 'failed' ? 1.5 : 1
  const cy = b.y + b.h / 2
  const dotX = b.x + 14
  let s = `<g data-id="${b.id}" class="node"${opts.dim ? ' opacity="0.45"' : ''}>`
  if (opts.title) s += `<title>${esc(opts.title)}</title>`
  s += `<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="${opts.small ? 11 : 9}" fill="${C.panel}" stroke="${stroke}" stroke-width="${sw}"/>`
  if (opts.status === 'running') s += glow(dotX, cy, color)
  if (opts.status === 'failed') s += glow(dotX, cy, color, 1.1, 5, 15)
  if (opts.status === 'warn' || opts.status === 'late' || opts.status === 'stalled') s += `<circle cx="${dotX}" cy="${cy}" r="8" fill="${color}" opacity="0.25"><animate attributeName="opacity" values="0.35;0.05;0.35" dur="2.4s" repeatCount="indefinite"/></circle>`
  s += `<circle cx="${dotX}" cy="${cy}" r="${opts.small ? 3.5 : 4.5}" fill="${color}"/>`
  if (opts.small) {
    s += `<text x="${dotX + 8}" y="${cy + 3.5}" font-size="10" fill="${C.cream}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${esc(b.label)}</text>`
  } else if (opts.sub) {
    const fit = Math.floor((b.w - 34) / 6.2)
    s += `<text x="${dotX + 12}" y="${cy - (opts.sub2 ? 7 : 2)}" font-size="12.5" font-weight="600" fill="${C.cream}" font-family="IBM Plex Sans, system-ui, sans-serif">${esc(cut(b.label, Math.floor((b.w - 34) / 6.9)))}</text>`
    s += `<text x="${dotX + 12}" y="${cy + (opts.sub2 ? 7 : 11)}" font-size="10" fill="${C.dim}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${esc(cut(opts.sub, fit))}</text>`
    if (opts.sub2) s += `<text x="${dotX + 12}" y="${cy + 19}" font-size="10" fill="${C.faint}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${esc(cut(opts.sub2, fit))}</text>`
  } else {
    s += `<text x="${dotX + 12}" y="${cy + 4}" font-size="12.5" font-weight="600" fill="${C.cream}" font-family="IBM Plex Sans, system-ui, sans-serif">${esc(b.label)}</text>`
  }
  return s + '</g>'
}

function pulseSvg(p: Pulse, now: number): string {
  const kind = p.lane.split(':')[0]
  const dur = laneSeconds(p.lane)
  const age = (now - p.at) / 1000
  if (age > dur + 0.2) return ''
  const begin = (-age).toFixed(2)
  if (kind === 'burst' || kind === 'blip') {
    const b = byId(p.lane.split(':')[1] ?? '')
    if (!b) return ''
    const cx = b.x + 14, cy = b.y + b.h / 2
    const r1 = kind === 'burst' ? 30 : 18
    return `<circle cx="${cx}" cy="${cy}" r="4" fill="none" stroke="${p.color}" stroke-width="2.5" opacity="0"><animate attributeName="r" values="4;${r1}" dur="${dur}s" begin="${begin}s" fill="freeze"/><animate attributeName="opacity" values="1;0" dur="${dur}s" begin="${begin}s" fill="freeze"/></circle>`
  }
  const path = lanePath(p.lane)
  if (!path) return ''
  const motion = `<animateMotion dur="${dur}s" begin="${begin}s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines="0.4 0 0.2 1" path="${path}"/>`
  const fade = `<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.08;0.85;1" dur="${dur}s" begin="${begin}s" fill="freeze"/>`
  return `<g opacity="0"><circle r="9" fill="${p.color}" opacity="0.22" filter="url(#soft)"/><circle r="3.6" fill="${p.color}"/><circle r="1.6" fill="#fff" opacity="0.9"/>${motion}${fade}</g>`
}

/* ------------------------------------------------------------------ *
 * The map
 * ------------------------------------------------------------------ */

function jobSub(j: Job | undefined, now: number): { sub: string; sub2?: string } {
  if (!j) return { sub: 'not reporting yet' }
  if (j.status === 'running' && j.since) return { sub: `running ${span(now - j.since)}`, sub2: j.next ? `then ${until(j.next, now)}` : undefined }
  if (!j.last) return { sub: j.status === 'manual' ? 'by hand only' : 'no check-in yet', sub2: j.next ? `next ${until(j.next, now)}` : undefined }
  const lastWord = j.status === 'failed' ? (j.id === 'contracts-complete' ? 'waiting' : 'failed') : j.status === 'warn' ? 'needs a look' : j.status === 'late' ? 'late · last' : j.last.state === 'cancelled' ? 'stopped' : 'ok'
  return { sub: `${lastWord} ${when(j.last.t, now)}`, sub2: j.next ? `next ${until(j.next, now)}` : undefined }
}

// A group's two lines: how many of its jobs are off, then its lead job's last run.
export function groupSub(id: string, jobs: Map<string, Job>, now: number): { sub: string; sub2?: string } {
  const list = (GROUPS[id] || []).map((j) => jobs.get(j)).filter(Boolean) as Job[]
  const red = list.filter((j) => j.status === 'failed').length
  const late = list.filter((j) => j.status === 'late' || j.status === 'stalled').length
  const lead = jobSub(jobs.get(leadJob(id)), now)
  const n = (GROUPS[id] || []).length
  const sub = red ? `${red} of ${n} jobs red` : late ? `${late} of ${n} jobs late` : `${n} jobs · ${lead.sub}`
  return { sub, sub2: lead.sub2 }
}

// A Muse platform's two lines: how its posting stands, then the account's followers.
export function socialSub(j: Job | undefined, p: SocialPlatform | undefined, now: number): { sub: string; sub2?: string } {
  const f = p?.metrics?.followers
  const ch = p?.change7?.followers
  const sub2 = f != null ? `${num(f)} followers${ch ? ` ${ch > 0 ? '+' : '−'}${num(Math.abs(ch))}` : ''}` : p ? 'numbers in' : undefined
  if (!j || !j.last) return { sub: 'no check-in yet', sub2 }
  if (j.status === 'failed') return { sub: `failed ${ago(j.lastFail || j.last.t, now)}`, sub2 }
  if (j.status === 'late') return { sub: `late · last ${ago(j.last.t, now)}`, sub2 }
  return { sub: j.lastPost ? `posted ${ago(j.lastPost.t, now)}` : 'no posts yet', sub2 }
}

// A canceled deploy was superseded (or is a branch Vercel skips): it says nothing about the site.
export function latestProduction(deploys: Feed['deploys'] | undefined): Deploy | null {
  return deploys?.list?.find((d) => d.target === 'production' && d.state !== 'CANCELED') || null
}

export function deployStatus(d: Deploy | null): 'deploy-ok' | 'deploy-error' | 'deploy-building' | 'waiting' {
  if (!d) return 'waiting'
  if (d.state === 'READY') return 'deploy-ok'
  if (d.state === 'ERROR') return 'deploy-error'
  return 'deploy-building'
}

export function summary(feed: Feed | null): { text: string; worst: JobStatus | 'none' } {
  if (!feed) return { text: 'connecting…', worst: 'none' }
  const n = (s: string) => feed.jobs.filter((j) => j.status === s).length
  const red = n('failed'), warn = n('warn'), late = n('late') + n('stalled'), run = n('running'), ok = n('ok')
  const parts = [`${ok} green`]
  if (run) parts.push(`${run} running`)
  if (warn) parts.push(`${warn} to look at`)
  if (late) parts.push(`${late} late`)
  parts.push(`${red} red`)
  return { text: parts.join(' · '), worst: red ? 'failed' : warn ? 'warn' : late ? 'late' : run ? 'running' : 'ok' }
}

export function drawMap(feed: Feed | null, reach: Reach | null, pulses: Pulse[], now: number, selected: string | null): string {
  const jobs = new Map((feed?.jobs || []).map((j) => [j.id, j]))
  const color = (id: string) => STATUS_COLOR[(jobs.get(id)?.status || 'waiting') as JobStatus]
  const dep = latestProduction(feed?.deploys)
  const depStat = deployStatus(dep)
  const watch = jobs.get('site-watch')
  const sum = summary(feed)

  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${MAP_W}" height="${MAP_H}" viewBox="0 0 ${MAP_W} ${MAP_H}" font-family="IBM Plex Sans, system-ui, sans-serif">`
  s += `<defs><filter id="soft" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation="3"/></filter>`
  s += `<radialGradient id="vignette" cx="50%" cy="40%" r="75%"><stop offset="0" stop-color="#132A45"/><stop offset="1" stop-color="${C.bg}"/></radialGradient>`
  s += `<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#16304F" stroke-width="0.6"/></pattern></defs>`
  s += `<rect width="${MAP_W}" height="${MAP_H}" rx="14" fill="url(#vignette)"/><rect width="${MAP_W}" height="${MAP_H}" rx="14" fill="url(#grid)" opacity="0.55"/>`

  // Title band
  s += `<text x="24" y="26" font-size="10.5" letter-spacing="2.2" fill="${C.gold}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">WESTERN CONFERENCE ELITISTS</text>`
  s += `<text x="300" y="27" font-size="19" fill="${C.cream}" font-family="Newsreader, Georgia, serif" font-style="italic">Control Room</text>`
  const sumColor = sum.worst === 'failed' ? STATUS_COLOR.failed : sum.worst === 'warn' || sum.worst === 'late' ? STATUS_COLOR.late : sum.worst === 'running' ? STATUS_COLOR.running : STATUS_COLOR.ok
  const sumX = MAP_W - 24 - sum.text.length * 6.7 - 12
  s += `<circle cx="${sumX}" cy="22" r="4" fill="${sumColor}"/>${sum.worst === 'failed' || sum.worst === 'running' ? glow(sumX, 22, sumColor, sum.worst === 'failed' ? 1.1 : 1.6) : ''}`
  s += `<text x="${MAP_W - 24}" y="26" text-anchor="end" font-size="11" fill="${C.cream}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${esc(sum.text)}</text>`
  s += `<rect x="24" y="36" width="${MAP_W - 48}" height="2" fill="${C.gold}" opacity="0.85"/>`

  // Column heads and group boxes
  const head = (x: number, t: string) => `<text x="${x}" y="${TOP + 38}" font-size="9.5" letter-spacing="1.8" fill="${C.goldSoft}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${t}</text>`
  s += head(SRC_X, 'SOURCES') + head(ENG_X, 'ENGINES') + head(SITE_X, 'THE SITE') + head(REACH_X, 'REACH')
  // Group labels sit in the box's bottom corner, clear of the nodes.
  const groupBox = (y: number, h: number, label: string, labelY = h - 6) =>
    `<rect x="${ENG_X - 14}" y="${y + TOP}" width="${ENG_W + 28}" height="${h}" rx="12" fill="${C.group}" stroke="${C.wireDim}" stroke-dasharray="3 4"/><text x="${ENG_X + ENG_W + 8}" y="${y + TOP + labelY}" text-anchor="end" font-size="8.5" letter-spacing="1.6" fill="${C.faint}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${label}</text>`
  s += groupBox(44, 176, 'YOUR MAC', 11) + groupBox(227, 526, 'GITHUB ACTIONS')
  // The checks band, full width, a column per sport
  // five rows of chips (the fifth ends 178 below the band's top), then the label on a strip of its own: until Dec 2026
  // it sat level with the fourth row and a fourth chip in the right-hand column covered it ("Data Room = main")
  s += `<rect x="24" y="${CHECK_Y + TOP}" width="${MAP_W - 48}" height="226" rx="12" fill="${C.group}" stroke="${C.wireDim}" stroke-dasharray="3 4"/>`
  s += `<text x="${MAP_W - 32}" y="${CHECK_Y + TOP + 220}" text-anchor="end" font-size="8.5" letter-spacing="1.6" fill="${C.faint}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">CHECKS · THEY WATCH, THEY DON'T PUBLISH</text>`
  CHECK_COLUMNS.forEach((c, i) => {
    const bad = c.chips.filter(([id]) => jobs.get(id)?.status === 'failed').length
    s += `<text x="${CHECK_X + i * CHECK_COL + 2}" y="${CHECK_Y + TOP + 22}" font-size="9" letter-spacing="1.5" fill="${bad ? STATUS_COLOR.failed : C.goldSoft}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${esc(c.head)}${bad ? ` · ${bad}` : ''}</text>`
  })

  // Wires (under everything)
  const W = (d: string, active: string | null, dashed = false, dim = false) => {
    let w = `<path d="${d}" fill="none" stroke="${dim ? C.wireDim : C.wire}" stroke-width="1.4"${dashed ? ' stroke-dasharray="3 5"' : ''}/>`
    if (active) w += `<path d="${d}" fill="none" stroke="${active}" stroke-width="2" stroke-dasharray="5 11" opacity="0.85"><animate attributeName="stroke-dashoffset" values="16;0" dur="0.7s" repeatCount="indefinite"/></path>`
    return w
  }
  for (const e of ENGINES) {
    const running = jobs.get(leadJob(e.id))?.status === 'running'
    for (const f of e.from) s += W(wire(byId(f)!, e), running ? STATUS_COLOR.running : null)
    if (e.pushes) s += W(wire(e, byId('deploy')!), null)
  }
  s += W(trackingWire(), jobs.get('basketball-tracking')?.status === 'running' ? STATUS_COLOR.running : null, true)
  s += W(lanePath('deploy:')!, depStat === 'deploy-building' ? STATUS_COLOR.running : null)
  s += W(lanePath('watch:')!, watch?.status === 'running' ? STATUS_COLOR.running : null, true, true)
  const site = byId('site')!, store = byId('store')!
  s += W(`M${site.x + site.w / 2},${site.y + site.h} L${store.x + store.w / 2},${store.y}`, null)
  for (const r of REACH) s += W(lanePath(`reach:${r.id}`)!, null, !r.live, !r.live)
  for (const so of SOCIAL) s += W(lanePath(`reach:${so.id}`)!, null, !jobs.get(so.id)?.last, !jobs.get(so.id)?.last)

  // Lights in flight
  for (const p of pulses) s += pulseSvg(p, now)

  // Nodes
  for (const b of SOURCES) s += nodeBox(b, { color: C.goldSoft, title: `${b.label}: where the data comes from` })
  for (const e of ENGINES) {
    if (GROUPS[e.id]) {
      const st = groupStatus(e.id, jobs)
      s += nodeBox(e, { color: STATUS_COLOR[st], status: st, ...groupSub(e.id, jobs, now), selected: selected === e.id || GROUPS[e.id]!.includes(selected || ''), title: `${e.label}: ${GROUPS[e.id]!.length} jobs, ${STATUS_WORD[st]} (click to open)` })
      continue
    }
    const j = jobs.get(e.id)
    const st = j?.status || 'waiting'
    s += nodeBox(e, { color: color(e.id), status: st, ...jobSub(j, now), selected: selected === e.id, title: j ? `${j.name}: ${STATUS_WORD[st]}` : e.label })
  }
  for (const w of [...MAC_CHIPS, ...WATCHERS]) {
    const j = jobs.get(w.id)
    s += nodeBox(w, { color: color(w.id), status: j?.status, small: true, selected: selected === w.id, title: j ? `${j.name}: ${STATUS_WORD[j.status]}` : w.label })
  }
  // Site column
  const depBox = byId('deploy')!
  const depSub = dep ? `${dep.state === 'READY' ? 'live' : dep.state.toLowerCase()} ${dep.ready || dep.created ? when((dep.ready || dep.created)!, now) : ''}` : feed?.deploys?.error ? 'can\'t read deploys' : 'no deploys yet'
  s += nodeBox(depBox, { color: STATUS_COLOR[depStat], status: depStat === 'deploy-building' ? 'running' : depStat === 'deploy-error' ? 'failed' : undefined, sub: depSub, sub2: dep?.message ? cut(dep.message, 30) : undefined, selected: selected === 'deploy' })
  const siteDown = watch?.status === 'failed'
  s += nodeBox(site, { color: siteDown ? STATUS_COLOR.failed : watch?.last ? STATUS_COLOR.ok : C.faint, status: siteDown ? 'failed' : undefined, sub: siteDown ? 'trouble: see Site watch' : watch?.last ? `up · checked ${ago(watch.last.t, now)}` : 'not checked yet', sub2: watch?.last?.detail ? watch.last.detail.replace(/^(All good|Trouble): /, '') : undefined, selected: selected === 'site' })
  s += nodeBox(store, { color: reach && !reach.keys?.error ? STATUS_COLOR.ok : C.faint, sub: 'Upstash', sub2: 'keys · Dynasty · usage' })

  // Reach column
  const v = reach?.visits, c = reach?.connector
  const reachSub2: Record<string, string | undefined> = {
    visitors: v?.today ? `${num(v.today.pageviews)} page views` : undefined,
    connector: c && c.connectionsToday != null ? `${num(c.connectionsToday)} connections` : undefined,
  }
  const reachSub: Record<string, string> = {
    visitors: v?.today ? `${num(v.today.visitors)} today` : v?.error ? 'not readable' : '…',
    connector: c && c.today != null ? `${num(c.today)} calls today` : c?.error ? 'not readable' : '…',
    founding: reach?.keys?.founding != null ? `${num(reach.keys.founding)} keys` : '…',
    newsletter: reach?.newsletter?.subscribers != null ? `${num(reach.newsletter.subscribers)} subscribers` : reach?.newsletter?.error ? 'not readable' : '…',
    dynasty: reach?.dynasty?.ballots != null ? `${num(reach.dynasty.ballots)} cast` : '…',
  }
  for (const r of REACH) {
    s += r.live
      ? nodeBox(r, { color: C.gold, sub: reachSub[r.id], sub2: reachSub2[r.id], selected: selected === r.id })
      : nodeBox(r, { color: C.faint, dim: true, small: true, title: `${r.label.replace(' · not yet', '')}: not connected yet` })
  }

  // Instagram, Threads, Facebook (Muse)
  const first = SOCIAL[0]!
  s += `<text x="${REACH_X + 2}" y="${first.y - 9}" font-size="8.5" letter-spacing="1.6" fill="${C.goldSoft}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">POSTED BY MUSE</text>`
  for (const so of SOCIAL) {
    const j = jobs.get(so.id)
    const st = j?.status || 'waiting'
    const p = reach?.social?.platforms?.[so.platform]
    s += nodeBox(so, { color: color(so.id), status: st, ...socialSub(j, p, now), selected: selected === so.id, title: j ? `${j.name}: ${STATUS_WORD[st]}` : `${so.label} (Muse)` })
  }

  // Legend
  const L = [['running', 'running'], ['ok', 'green'], ['late', 'late'], ['failed', 'red'], ['waiting', 'no check-in']] as const
  let lx = 24
  for (const [k, word] of L) {
    s += `<circle cx="${lx + 4}" cy="${MAP_H - 16}" r="4" fill="${STATUS_COLOR[k]}"/><text x="${lx + 13}" y="${MAP_H - 12.5}" font-size="10" fill="${C.dim}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${word}</text>`
    lx += 22 + word.length * 6.4
  }
  s += `<text x="${MAP_W - 24}" y="${MAP_H - 12.5}" text-anchor="end" font-size="10" fill="${C.faint}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">each light is a real event · ${feed ? `as of ${clock(feed.now)}` : 'waiting for the feed'}</text>`
  return s + '</svg>'
}

/* ------------------------------------------------------------------ *
 * The timeline: the last 24 hours and the next 12, a row per job
 * ------------------------------------------------------------------ */

export const TIMELINE_ORDER = [
  'basketball-tracking', 'news', 'cbb-mac-pull', 'cbb-copies', 'cfb-mac-archive', 'gm-mac-pull', 'contracts-refresh', 'contracts-complete', 'contracts-outside',
  'basketball-savant', 'basketball-history', 'gm-savant', 'gm-front-office', 'college-savant', 'international-savant', 'college-football-savant', 'football-savant', 'football-injuries',
  'ufc-savant', 'weekly-snapshot', 'football-rebuild',
  'basketball-freshness', 'gm-savant-freshness', 'gm-savant-refit', 'college-savant-freshness', 'international-savant-freshness', 'college-football-savant-freshness',
  'teams-agree', 'cbb-predictions', 'cbb-next', 'dataroom-nba', 'dataroom-cbb', 'dataroom-nfl', 'dataroom-cfb', 'dataroom-ufc', 'dataroom-live', 'dataroom-health',
  'connector-freshness-nba', 'connector-freshness-cbb', 'connector-freshness-intl', 'connector-freshness-nfl', 'connector-freshness-cfb', 'connector-freshness-ufc',
  'ufc-savant-freshness', 'ufc-upcoming',
  'connector-coverage', 'bug-checks', 'sparse-checkout-check', 'deploy-batch', 'site-watch',
  'muse-instagram', 'muse-threads', 'muse-facebook',
]

type Seg = { a: number; b: number; state: string; open?: boolean }

function segments(events: FeedEvent[], now: number): { bars: Seg[]; dots: FeedEvent[] } {
  const bars: Seg[] = [], dots: FeedEvent[] = []
  let open: FeedEvent | null = null
  for (const e of events) {
    if (e.state === 'start') { open = e; continue }
    if (open && e.t - open.t < 7 * HOUR) { bars.push({ a: open.t, b: e.t, state: e.state }); open = null }
    else dots.push(e)
  }
  if (open && now - open.t < 7 * HOUR) bars.push({ a: open.t, b: now, state: 'running', open: true })
  return { bars, dots }
}

const stateColor = (st: string) => st === 'success' ? STATUS_COLOR.ok : st === 'failure' ? STATUS_COLOR.failed : st === 'running' ? STATUS_COLOR.running : STATUS_COLOR.cancelled

export function drawTimeline(feed: Feed | null, now: number): string {
  const rows = TIMELINE_ORDER.map((id) => feed?.jobs.find((j) => j.id === id)).filter(Boolean) as Job[]
  for (const j of feed?.jobs || []) if (!TIMELINE_ORDER.includes(j.id)) rows.push(j)
  const RH = 30, TOPH = 54, LABEL = 262, X1 = 976
  const H = TOPH + (rows.length + 1) * RH + 30
  const from = now - DAY, to = now + 12 * HOUR
  const x = (t: number) => LABEL + ((t - from) / (to - from)) * (X1 - LABEL)

  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${MAP_W}" height="${H}" viewBox="0 0 ${MAP_W} ${H}" font-family="IBM Plex Sans, system-ui, sans-serif">`
  s += `<rect width="${MAP_W}" height="${H}" rx="14" fill="${C.bg}"/>`
  s += `<text x="24" y="26" font-size="10.5" letter-spacing="2.2" fill="${C.gold}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">THE LAST 24 HOURS · THE NEXT 12</text>`
  s += `<rect x="24" y="36" width="${MAP_W - 48}" height="2" fill="${C.gold}" opacity="0.85"/>`
  // the future, shaded
  s += `<rect x="${x(now)}" y="${TOPH - 6}" width="${X1 - x(now)}" height="${H - TOPH - 18}" fill="#11243C" opacity="0.7"/>`
  // hour lines every 3 hours, Eastern
  for (let t = Math.ceil(from / HOUR) * HOUR; t <= to; t += HOUR) {
    const e = eastern(t)
    if (e.h % 3 !== 0) continue
    const label = e.h === 0 ? `${DOW[e.dow]}` : `${e.h % 12 === 0 ? 12 : e.h % 12}${e.h < 12 ? 'a' : 'p'}`
    s += `<line x1="${x(t)}" y1="${TOPH - 6}" x2="${x(t)}" y2="${H - 24}" stroke="${e.h === 0 ? C.wire : '#18304D'}" stroke-width="${e.h === 0 ? 1.2 : 0.8}"/>`
    s += `<text x="${x(t)}" y="${TOPH - 12}" text-anchor="middle" font-size="9.5" fill="${e.h === 0 ? C.gold : C.faint}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">${label}</text>`
  }
  const events = feed?.events || []
  rows.forEach((j, i) => {
    const y = TOPH + i * RH + RH / 2
    s += `<rect x="16" y="${y - RH / 2 + 2}" width="${MAP_W - 32}" height="${RH - 4}" rx="6" fill="${i % 2 ? 'transparent' : '#0F2036'}" opacity="0.8"/>`
    s += `<circle cx="32" cy="${y}" r="4" fill="${STATUS_COLOR[j.status]}"/>`
    if (j.status === 'running') s += glow(32, y, STATUS_COLOR.running)
    s += `<text x="44" y="${y + 4}" font-size="11.5" fill="${C.cream}">${esc(cut(j.name, 34))}</text>`
    const mine = events.filter((e) => e.job === j.id && e.t >= from - 7 * HOUR).sort((a, b) => a.t - b.t)
    const { bars, dots } = segments(mine, now)
    for (const b of bars) {
      if (b.b < from) continue
      const xa = Math.max(LABEL, x(b.a)), xb = Math.max(xa + 6, x(b.b))
      s += `<rect x="${xa}" y="${y - 6}" width="${xb - xa}" height="12" rx="4" fill="${stateColor(b.state)}" opacity="${b.open ? 0.9 : 0.75}">${b.open ? `<animate attributeName="opacity" values="0.95;0.45;0.95" dur="1.4s" repeatCount="indefinite"/>` : ''}<title>${esc(`${j.name}: ${b.open ? 'running since' : b.state} ${clock(b.a)}${b.open ? '' : `–${clock(b.b)}`}`)}</title></rect>`
    }
    for (const d of dots) {
      if (d.t < from) continue
      const cx = x(d.t)
      s += d.state === 'failure'
        ? `<path d="M${cx},${y - 6} L${cx + 6},${y} L${cx},${y + 6} L${cx - 6},${y} Z" fill="${STATUS_COLOR.failed}"><title>${esc(`${j.name} failed ${clock(d.t)}`)}</title></path>`
        : `<circle cx="${cx}" cy="${y}" r="4.2" fill="${stateColor(d.state)}"><title>${esc(`${j.name} ${d.state} ${clock(d.t)}${d.detail ? `: ${d.detail}` : ''}`)}</title></circle>`
    }
    for (const u of feed?.upcoming || []) {
      if (u.job !== j.id) continue
      s += `<circle cx="${x(u.t)}" cy="${y}" r="3.6" fill="none" stroke="${C.dim}" stroke-width="1.2" opacity="0.8"><title>${esc(`${j.name} due ${clock(u.t)}`)}</title></circle>`
    }
  })
  // deploys row
  const dy = TOPH + rows.length * RH + RH / 2
  s += `<circle cx="32" cy="${dy}" r="4" fill="${C.gold}"/><text x="44" y="${dy + 4}" font-size="11.5" fill="${C.cream}">Vercel deploys</text>`
  for (const d of feed?.deploys?.list || []) {
    const t = d.created || 0
    if (t < from || d.state === 'CANCELED') continue
    const col = d.state === 'READY' ? (d.target === 'production' ? C.gold : C.goldSoft) : d.state === 'ERROR' ? STATUS_COLOR.failed : STATUS_COLOR.running
    s += `<rect x="${x(t) - 4}" y="${dy - 4}" width="8" height="8" rx="1.5" fill="${col}" transform="rotate(45 ${x(t)} ${dy})"><title>${esc(`Deploy ${d.state.toLowerCase()} ${clock(t)}${d.message ? `: ${d.message}` : ''}`)}</title></rect>`
  }
  // now
  s += `<line x1="${x(now)}" y1="${TOPH - 8}" x2="${x(now)}" y2="${H - 24}" stroke="${C.gold}" stroke-width="1.6"/>`
  s += `<circle cx="${x(now)}" cy="${TOPH - 8}" r="3.5" fill="${C.gold}">${'<animate attributeName="r" values="3.5;6;3.5" dur="2s" repeatCount="indefinite"/>'}</circle>`
  s += `<text x="${x(now) + 6}" y="${H - 10}" font-size="9.5" fill="${C.gold}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">now ${clock(now)}</text>`
  // key
  s += `<text x="24" y="${H - 10}" font-size="9.5" fill="${C.faint}" font-family="IBM Plex Mono, ui-monospace, Menlo, monospace">bar = a run · dot = a check-in · red ◆ = failed · ○ = due</text>`
  return s + '</svg>'
}

export function timelineHeight(feed: Feed | null): number {
  const n = Math.max(TIMELINE_ORDER.length, feed?.jobs.length || 0)
  return 54 + (n + 1) * 30 + 30
}
