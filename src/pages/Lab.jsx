// WCE Lab: the Leaderboard and Chart Builder for every Savant (/lab).
//
// Everything a reader builds is in the address bar, so every view is a link. Values come from
// lab-data/ (scripts/lib/lab-data.mjs); ranking and custom stats are in src/lab/engine.js.
//
// Layout (Lab 1.1): a start screen with three ways in and what readers ran this week; then one
// sentence that sets the view ("Rank players in 2026-27 by Savant value compared with all
// players"), one card holding the refinements, and the table or chart. Every 1.0 feature is
// still here, behind Filters, Share and the stat picker.

import { useEffect, useMemo, useRef, useState } from 'react'
import Loading from '../components/Loading.jsx'
import { createPortal, flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { useLocation, useNavigate } from 'react-router-dom'
import '../lab/lab.css'
import usePageMeta from '../lib/usePageMeta.js'
import {
  MAX_CUSTOMS, SPORT_NAMES, SPORT_ORDER, bestThree, blendDefaults, blendable, colorAt, csvNumber, decodeState, earlierValue,
  encodeState, endWords, faceOf, filterRows, fmt, listOrder, loadIndex, loadMeta, loadSeason, lowSet, makeRanker, miss, moreFor, norm, ordinal, parseFormula,
  ROLES, roleLine, roleTag, rowFinder, rowWith, saveCustom, seasonTag, spread, toCSV, trackedIn, withIds,
} from '../lab/engine.js'
import { Bars, Defs, Dumbbell, POS_COLORS, RollChart, Scatter, Spark, Swarm, Trend } from '../lab/charts.jsx'
import { renderShare } from '../lab/share.js'
import { ZoomScatter } from '../lab/zoom.jsx'
import { ROLL_GROUPS, ROLL_SPORTS, ROLL_STATS, ROLL_WINDOWS, FMT as ROLL_FMT, baseline, hotCold, leagueLine, loadRollIndex, loadRollSeason, peaks, rollWindows, unpack } from '../lab/roll.js'

const MAX_COLS = 10
// a season in progress with estimates to settle small samples on (coaches and teams have none)
const canSettle = (f) => !!(f && f.in_progress && f.est && Object.keys(f.est).length)
const plural = (n) => (/(ch|sh|s|x)$/.test(n) ? n + 'es' : n + 's')
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s)
const CHARTS = [
  ['scatter', 'Scatter', 'Any stat against any stat'],
  ['bars', 'Ranked bars', 'The top of one stat'],
  ['swarm', 'Distribution', 'Where everyone sits'],
  ['dumbbell', 'Then vs now', 'Who moved most since a past season'],
  ['trend', 'Careers', '{Nouns} across their seasons'],
]
// players only, where the build wrote per-game files (src/lab/roll.js)
const ROLL_TYPE = ['roll', 'Rolling', 'Hot and cold stretches over the last N games, shots, minutes or days']
const ROLL_GROUP_NAMES = Object.fromEntries(ROLL_GROUPS)
const PER_WORDS = { g: ' a game', 36: ' per 36 minutes', 100: ' per 100 possessions' }
const BASES = [['league', 'League'], ['pos', 'Position'], ['cohort', 'Your filters']]
const FONT_HREF = 'https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@400;500;600&display=swap'

const toNum = (v) => (v == null || v === '' ? null : Number.isFinite(+v) ? +v : null)
const short = (n) => { const p = String(n).split(' '); return p.length > 1 ? p[0][0] + '. ' + p.slice(1).join(' ') : n }
const chartType = (E, ct, canRoll) => { const types = [...(E.chartTypes ? CHARTS.filter((c) => E.chartTypes.includes(c[0])) : CHARTS), ...(canRoll ? [ROLL_TYPE] : [])]; return [types, types.some((c) => c[0] === ct) ? ct : 'scatter'] }

function useLabState() {
  const loc = useLocation()
  const nav = useNavigate()
  const st = useMemo(() => decodeState(loc.search), [loc.search])
  const set = (patch, push = false) => {
    const next = { ...st, ...patch }
    for (const k of Object.keys(next)) if (next[k] == null || next[k] === '' || (Array.isArray(next[k]) && !next[k].length && k !== 'c')) delete next[k]
    const q = encodeState(next)
    nav({ pathname: '/lab', search: q ? '?' + q : '' }, { replace: !push })
  }
  return [st, set]
}

// ---- small icons (stroke icons, 16px) ---------------------------------------------------------

const I = {
  list: <path d="M3 4h10M3 8h10M3 12h10" />,
  dots: <><circle cx="4" cy="11" r="1.3" /><circle cx="7.5" cy="6.5" r="1.3" /><circle cx="12" cy="4" r="1.3" /><circle cx="10.5" cy="9" r="1.3" /></>,
  bars: <path d="M3 4h9M3 8h6M3 12h4" />,
  dist: <path d="M3 13V9M6 13V5M9 13V3M12 13V8" />,
  dumb: <><path d="M4 5v6M12 5v6M4 8h8" /></>,
  line: <path d="M2 12l4-4 3 2 5-6" />,
  wave: <path d="M1.5 9.5c1.6-5 3.4-5 5 0s3.4 5 5 0 2-3 3-3" />,
  share: <><path d="M8 10V2M5 5l3-3 3 3" /><path d="M3 9v4h10V9" /></>,
  plus: <path d="M8 3v10M3 8h10" />,
  filter: <path d="M2 4h12M4.5 8h7M7 12h2" />,
  spark: <path d="M8 2v3M8 11v3M2 8h3M11 8h3M4 4l2 2M10 10l2 2M12 4l-2 2M6 10l-2 2" />,
  search: <><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14" /></>,
  full: <path d="M2 6V2h4M14 6V2h-4M2 10v4h4M14 10v4h-4" />,
  swap: <path d="M4 3v10M4 13l-2-2M4 13l2-2M12 13V3M12 3l-2 2M12 3l2 2" />,
  arrow: <path d="M3 8h10M9 4l4 4-4 4" />,
  x: <path d="M4 4l8 8M12 4l-8 8" />,
}
const Icon = ({ n }) => <svg className="lab-ic" viewBox="0 0 16 16" aria-hidden="true">{I[n]}</svg>

// ---- the page ---------------------------------------------------------------------------------

export default function Lab() {
  const [st, set] = useLabState()
  const [index, setIndex] = useState(null)
  const [meta, setMeta] = useState(null)
  const [err, setErr] = useState(null)

  // Keep in step with PAGES in scripts/lib/seo-build.mjs (npm run check:seo compares them).
  usePageMeta(
    'WCE Lab: Leaderboard and Chart Builder for Every Savant',
    "Build any leaderboard and chart any stat from WCE's Savants: rank against the league, a position or your own filters, make your own stats and share the image. Free.",
  )
  useEffect(() => { loadIndex().then(setIndex).catch((e) => setErr(e.message)) }, [])
  // the Lab's typeface, loaded only on this page
  useEffect(() => {
    if (document.querySelector('link[data-lab-font]')) return
    const l = document.createElement('link')
    l.rel = 'stylesheet'; l.href = FONT_HREF; l.dataset.labFont = '1'
    document.head.appendChild(l)
  }, [])

  const sports = index ? SPORT_ORDER.map((s) => index.sports.find((x) => x.sport === s) || { sport: s, soon: true }) : []
  const sport = st.sport && index && index.sports.some((x) => x.sport === st.sport) ? st.sport : (index && index.sports[0] && index.sports[0].sport)

  useEffect(() => {
    if (!sport) return
    setMeta(null)
    loadMeta(sport).then(setMeta).catch((e) => setErr(e.message))
  }, [sport])

  const entityKeys = meta ? Object.keys(meta.entities) : []
  const entity = meta ? (meta.entities[st.e] ? st.e : entityKeys[0]) : null
  const E = meta && entity ? meta.entities[entity] : null
  // the start screen: nothing chosen yet but (maybe) a sport
  const atStart = Object.keys(st).every((k) => k === 'sport')
  const mode = st.m === 'chart' ? 'chart' : 'lb'

  return (
    <div className="lab">
      <div className="lab-wrap">
        <header className="lab-top">
          <div>
            <h1 className="lab-h1">Lab</h1>
            <p className="lab-dek">Rank or chart any stat on every Savant, against the pool you choose.{atStart ? ' Pick a starting point; you can change anything after.' : ''}</p>
          </div>
          {!atStart && (
            <div className="lab-seg" role="group" aria-label="Mode">
              <button type="button" className={mode === 'lb' ? 'on' : ''} onClick={() => set({ m: null }, true)}><Icon n="list" />Leaderboard</button>
              <button type="button" className={mode === 'chart' ? 'on' : ''} onClick={() => set({ m: 'chart' }, true)}><Icon n="dots" />Chart</button>
            </div>
          )}
        </header>
        <nav className="lab-tabs" aria-label="Sport">
          {sports.map((s) => (
            <button key={s.sport} type="button" disabled={s.soon} aria-pressed={s.sport === sport} className={s.sport === sport ? 'on' : ''}
              onClick={() => set(atStart ? { sport: s.sport } : { sport: s.sport, e: null, s: null, s0: null, r: null, c: null, x: null, y: null, hl: null, cx: null, pos: null, tm: null, cf: null, ro: null }, true)}>
              {SPORT_NAMES[s.sport]}{s.soon && <span className="lab-soon">soon</span>}
            </button>
          ))}
        </nav>
        {err && <p className="lab-error">The Lab could not load its data ({err}). Try again in a minute.</p>}
        {!err && !E && <Loading kind={atStart ? 'title cards' : 'tabs rows'} label="Loading WCE Lab" />}
        {E && atStart && <Start key={sport} sport={sport} meta={meta} entity={entity} E={E} set={set} />}
        {E && !atStart && <Builder key={sport + entity} sport={sport} meta={meta} entity={entity} E={E} st={st} set={set} entityKeys={entityKeys} />}
      </div>
    </div>
  )
}

// ---- start screen -------------------------------------------------------------------------------

// What readers ran in the last 7 days (api/trending.js, ns=lab), fetched once a visit.
let popularP = null
const loadPopular = () => (popularP || (popularP = fetch('/api/trending?ns=lab').then((r) => (r.ok ? r.json() : null)).catch(() => null)))

// one Lab view as recorded: sport.entity.mode.a.b.pos
function parseView(id) {
  const [sport, entity, mode, a, b, pos] = String(id).split('.')
  return { sport, entity, mode, a, b: b || null, pos: pos || null }
}

function Start({ sport, meta, entity, E, set }) {
  const [d, setD] = useState(null)
  const [pop, setPop] = useState(null)
  useEffect(() => { let live = true; loadSeason(sport, entity, E.open).then((x) => live && setD(x)).catch(() => {}); return () => { live = false } }, [sport, entity, E.open])
  useEffect(() => { let live = true; loadPopular().then((x) => live && setPop(x || { ids: [] })); return () => { live = false } }, [])
  const ranker = useMemo(() => (d ? makeRanker(d, E.stats, { settled: canSettle(d) }) : null), [d, E.stats])
  const byKey = useMemo(() => new Map(E.stats.map((s) => [s.key, s])), [E.stats])
  const rankKey = E.defaults.rank
  const top = useMemo(() => {
    if (!ranker) return []
    const col = ranker.values(rankKey) || []
    const lower = byKey.get(rankKey) && byKey.get(rankKey).lower
    return col.map((v, i) => [v, i]).filter(([v, i]) => !miss(v) && d.q[i] && (!E.posRequired || d.pos[i] === E.defaults.pos)).sort((a, b) => (lower ? a[0] - b[0] : b[0] - a[0])).slice(0, 5).map(([v, i]) => ({ v, i, pct: ranker.pct(rankKey, i, (E.bases || BASES)[0][0]) }))
  }, [ranker, rankKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const pair = E.charts[0] || []
  const dots = useMemo(() => {
    if (!ranker || !pair[0]) return []
    const X = ranker.values(pair[0]) || [], Y = ranker.values(pair[1]) || []
    const pts = []
    X.forEach((x, i) => { if (d.q[i] && !miss(x) && !miss(Y[i])) pts.push([x, Y[i], d.pos[i]]) })
    return pts.slice(0, 400)
  }, [ranker]) // eslint-disable-line react-hooks/exhaustive-deps
  const max = top.length ? Math.max(...top.map((t) => Math.abs(t.v))) || 1 : 1
  const fmtR = (v, p) => fmt(byKey.get(rankKey) ? byKey.get(rankKey).unit : 'num1', v, p)

  // Popular right now: this sport's views that still exist, best first
  const popular = useMemo(() => {
    if (!pop || !pop.ids) return []
    const out = []
    for (const id of pop.ids) {
      const v = parseView(id)
      if (v.sport !== sport || !meta.entities[v.entity]) continue
      const E2 = meta.entities[v.entity]
      const has = (k) => E2.stats.some((s) => s.key === k)
      if (!has(v.a) || (v.b && !has(v.b))) continue
      if (v.pos && !(E2.positions || []).includes(v.pos)) continue
      out.push({ id, ...v, E: E2 })
      if (out.length >= 4) break
    }
    return out
  }, [pop, sport, meta])
  const noun = plural(E.noun)
  const viewLabel = (v) => {
    const lab = (k) => (v.E.stats.find((s) => s.key === k) || {}).label || k
    const posW = v.pos ? ', ' + ((v.E.posNoun && v.E.posNoun[v.pos]) || v.pos) + ' only' : ''
    if (v.mode === 'sc') {
      const hit = (v.E.charts || []).find((c) => c[0] === v.b && c[1] === v.a)
      return (hit ? hit[2] : `${lab(v.a)} against ${lab(v.b)}`) + posW
    }
    const pre = v.mode === 'lb' && (v.E.presets || []).find((p) => p.rank === v.a && (p.pos || null) === v.pos)
    return pre ? pre.name : `${lab(v.a)} leaders${posW}`
  }
  const MODE_NAMES = { lb: 'Leaderboard', sc: 'Scatter', bars: 'Ranked bars', swarm: 'Distribution', dumbbell: 'Then vs now', trend: 'Careers' }
  const openView = (v) => {
    if (v.mode === 'lb') set({ e: v.entity, r: v.a, pos: v.pos }, true)
    else if (v.mode === 'sc') set({ e: v.entity, m: 'chart', y: v.a, x: v.b, pos: v.pos }, true)
    else set({ e: v.entity, m: 'chart', ct: v.mode, r: v.a, pos: v.pos }, true)
  }
  const ideas = (E.presets || []).slice(0, 4)

  return (
    <div className="lab-start">
      <div className="lab-starts">
        <button type="button" className="lab-startcard" onClick={() => set({ e: entity, r: rankKey }, true)}>
          <div className="lab-ill">
            {top.map((t) => (
              <div key={t.i} className="lab-illrow">
                <Face src={faceOf(E, d, t.i)} kind={E.faceKind} size={28} />
                <span className="lab-illbar" style={{ width: `${Math.max(18, (Math.abs(t.v) / max) * 62)}%`, background: colorAt(t.pct) }}>{fmtR(t.v, t.pct)}</span>
                <span className="lab-illname">{d.name[t.i].split(' ').slice(-1)[0]}</span>
              </div>
            ))}
          </div>
          <div className="lab-starttx">
            <h3>Who's the best at something?</h3>
            <p>Rank every {SPORT_NAMES[sport] === 'UFC' ? 'UFC' : SPORT_NAMES[sport]} {E.noun} on any of {E.stats.length} stats, or on several at once.</p>
            <span className="lab-go">Build a leaderboard <Icon n="arrow" /></span>
          </div>
        </button>
        <button type="button" className="lab-startcard" onClick={() => set({ e: entity, m: 'chart' }, true)}>
          <div className="lab-ill"><MiniScatter pts={dots} /></div>
          <div className="lab-starttx">
            <h3>Plot any stat against any other</h3>
            <p>See every {E.noun} at once, then zoom in on anyone.</p>
            <span className="lab-go">Make a chart <Icon n="arrow" /></span>
          </div>
        </button>
        <button type="button" className="lab-startcard" onClick={() => set({ e: entity, r: rankKey, mk: '1' }, true)}>
          <div className="lab-ill">
            <div className="lab-illmaker">
              <small>Your stat</small>
              <b>Efficient volume</b>
              <code>{(pair[0] || 'a') + ' × ' + (pair[1] || 'b')}</code>
              <span><i>Blend</i><i className="on">Formula</i></span>
            </div>
          </div>
          <div className="lab-starttx">
            <h3>Invent your own stat</h3>
            <p>Blend percentiles or write a formula, then rank everyone on it.</p>
            <span className="lab-go">Open the stat maker <Icon n="arrow" /></span>
          </div>
        </button>
      </div>

      {popular.length >= 2 ? (
        <section className="lab-pop">
          <h2>Popular right now <span className="lab-live"><i />From what readers built in the last 7 days</span></h2>
          <div className="lab-popgrid">
            {popular.map((v) => (
              <button key={v.id} type="button" className="lab-popcard" onClick={() => openView(v)}>
                <b>{viewLabel(v)}</b>
                <small>{SPORT_NAMES[sport]} · {v.E.label} · {MODE_NAMES[v.mode]}</small>
              </button>
            ))}
          </div>
        </section>
      ) : ideas.length > 0 && (
        <section className="lab-pop">
          <h2>Ideas to start with</h2>
          <div className="lab-popgrid">
            {ideas.map((p) => (
              <button key={p.name} type="button" className="lab-popcard" onClick={() => set({ e: entity, r: p.rank, c: p.cols, pos: p.pos || null, amax: p.ageMax || null, mpg: p.min || null, rev: p.rev ? '1' : null }, true)}>
                <b>{p.name}</b>
                <small>{SPORT_NAMES[sport]} · {E.label} · Leaderboard</small>
              </button>
            ))}
          </div>
        </section>
      )}
      <p className="lab-foot">{noun[0].toUpperCase() + noun.slice(1)}, teams{Object.keys(meta.entities).some((k) => /coach/.test(k)) ? ', coaches' : ''}{meta.entities.gm ? ' and GMs' : ''} from {meta.product}. Every number is the one on the {meta.product} cards.</p>
    </div>
  )
}

function MiniScatter({ pts }) {
  if (!pts.length) return null
  const X = pts.map((p) => p[0]), Y = pts.map((p) => p[1])
  const x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y)
  return (
    <svg viewBox="0 0 300 150" className="lab-miniscatter" aria-hidden="true">
      {pts.map((p, i) => <circle key={i} cx={10 + ((p[0] - x0) / (x1 - x0 || 1)) * 280} cy={140 - ((p[1] - y0) / (y1 - y0 || 1)) * 130} r="3.2" fill={POS_COLORS[p[2]] || '#22395A'} fillOpacity=".7" />)}
    </svg>
  )
}

// ---- the builder ------------------------------------------------------------------------------

function Builder({ sport, meta, entity, E: E0, st, set, entityKeys }) {
  // A sport that ranks one position at a time (NFL) narrows the whole builder to it: its stats,
  // its starting columns and its chart starters.
  const posReq = !!E0.posRequired
  const curPos = posReq ? (E0.positions.includes(st.pos) ? st.pos : E0.defaults.pos) : (E0.positions && E0.positions.includes(st.pos) ? st.pos : 'All')
  const E = useMemo(() => {
    if (!posReq) return E0
    const bp = (E0.byPos && E0.byPos[curPos]) || {}
    return {
      ...E0,
      stats: E0.stats.filter((s) => !s.positions || s.positions.includes(curPos)),
      defaults: { ...E0.defaults, rank: bp.rank || E0.defaults.rank, cols: bp.cols || E0.defaults.cols },
      charts: bp.chart ? [bp.chart] : E0.charts,
    }
  }, [E0, curPos, posReq])
  const bases = E.bases || BASES
  const home = bases[0][0]
  const mode = st.m === 'chart' ? 'chart' : 'lb'
  const season = E.seasons.includes(st.s) ? st.s : E.open
  const multi = st.s0 && E.seasons.includes(st.s0) && st.s0 < season ? st.s0 : null
  const seasonsIn = multi ? E.seasons.filter((s) => s >= multi && s <= season).slice(0, 30) : [season]
  const sLab = (s) => (E.seasonLabels && E.seasonLabels[s]) || s
  const win = E.windows && E.windows.includes(st.w) && season === E.seasons[0] && !multi ? st.w : 'season'
  const customs = useMemo(() => withIds(st.cx).map((c) => ({ ...c, key: 'my' + c.k })), [st.cx])
  const statList = useMemo(() => [
    ...customs.map((c) => ({ key: c.key, label: c.name || 'My stat ' + c.key.slice(2), group: 'mine', sub: 'Your stats', unit: c.kind === 'blend' ? 'num1' : 'custom', custom: c, lower: false, what: c.kind === 'blend' ? 'Your blend: a weighted average of percentiles, 0 to 100.' : 'Your formula: ' + c.expr })),
    ...E.stats,
  ], [customs, E.stats])
  const byKey = useMemo(() => new Map(statList.map((s) => [s.key, s])), [statList])
  const rank = byKey.has(st.r) ? st.r : E.defaults.rank
  const cols = (st.c || E.defaults.cols).filter((k) => byKey.has(k) && k !== rank).slice(0, MAX_COLS)
  const basis = bases.some((b) => b[0] === st.b) ? st.b : home
  const display = st.d === 'pct' ? 'pct' : 'value'
  const settled = st.raw !== '1'
  const flip = st.rev === '1' // the other end of the list first
  const topN = st.n === 'all' ? Infinity : toNum(st.n) || 25
  // what is on a man's contract is there whether or not he has played enough to qualify, so those lists have everybody
  const everyone = (st.m === 'chart' && !st.ct ? [st.x, st.y] : [rank]).every((k) => byKey.has(k) && byKey.get(k).everyone)
  // starters or bench: not for rolling and career lines, which follow the men the reader picks
  const canRole = E.filters.includes('role') && !(mode === 'chart' && (st.ct === 'roll' || st.ct === 'trend'))
  const filters = {
    qualOnly: st.all !== '1' && !everyone,
    pos: curPos,
    role: canRole && ROLES.some(([k]) => k === st.ro) ? st.ro : '',
    team: st.tm || '',
    conf: st.cf || '',
    ageMin: toNum(st.amin), ageMax: toNum(st.amax), expMin: toNum(st.xmin), expMax: toNum(st.xmax),
    minKey: E.minStat ? E.minStat.key : null,
    minVal: toNum(st.mpg) || 0,
    search: st.q || '',
  }
  const canRoll = ROLL_SPORTS.includes(sport) && entity === 'player'
  const [types, ct] = chartType(E, st.ct, canRoll)
  const isRoll = mode === 'chart' && ct === 'roll'
  // rolling: the stat, the window and how counts are shown (a game or per 36)
  const rollStats = ROLL_STATS[sport] || []
  const rStat = rollStats.find((x) => x.key === st.rs) || rollStats[0]
  const rWin = ROLL_WINDOWS.find((w) => w[0] === st.rw) || ROLL_WINDOWS[0]
  const rN = Math.max(1, Math.min(rWin[0] === 'days' ? 365 : rWin[0] === 'g' ? 82 : 3000, Math.round(toNum(st.rn) || rWin[3])))
  const rPer = (st.rp === '36' || st.rp === '100') && rStat && rStat.kind === 'count' && rStat.per !== false ? st.rp : 'g'
  const [rollIndex, setRollIndex] = useState(null)
  useEffect(() => { if (isRoll && !rollIndex) loadRollIndex(sport).then(setRollIndex, () => setRollIndex({ seasons: [], failed: true })) }, [isRoll, sport]) // eslint-disable-line react-hooks/exhaustive-deps
  const rollSpan = Math.min(3, Math.max(1, toNum(st.ry) || 1))
  const rollSeasons = rollIndex && rollIndex.seasons ? rollIndex.seasons.filter((x) => x <= season).slice(0, rollSpan).reverse() : []
  const rollLabel = rStat ? rStat.label + (rStat.kind === 'count' ? PER_WORDS[rPer] : '') : ''
  const xk = byKey.has(st.x) ? st.x : (E.charts[0] || [])[0] || rank
  const yk = byKey.has(st.y) ? st.y : (E.charts[0] || [])[1] || rank
  const scatter = mode === 'chart' && ct === 'scatter'

  // ---- data ----
  const [files, setFiles] = useState({})
  const [loadErr, setLoadErr] = useState(null)
  const need = useMemo(() => {
    const out = new Set(seasonsIn)
    if (mode === 'chart' && ct === 'dumbbell') out.add(E.seasons.includes(st.s1) ? st.s1 : E.seasons[E.seasons.indexOf(season) + 1] || season)
    return [...out]
  }, [seasonsIn.join(), mode, ct, st.s1]) // eslint-disable-line react-hooks/exhaustive-deps
  const second = moreFor(E, [rank, ...cols, ...(scatter ? [xk, yk] : [])], customs)
  const has = (s) => files[s] && (!second || files[s].more || !second.seasons.includes(s))
  useEffect(() => {
    let live = true
    need.filter((s) => !has(s)).forEach((s) => loadSeason(sport, entity, s, second)
      .then((d) => { if (live) setFiles((f) => ({ ...f, [s]: d })) })
      .catch((e) => { if (live) setLoadErr(e.message) }))
    return () => { live = false }
  }, [need.join(), second]) // eslint-disable-line react-hooks/exhaustive-deps
  const ready = need.every(has)

  const rankers = useMemo(() => {
    const out = {}
    for (const s of Object.keys(files)) out[s] = makeRanker(files[s], E.stats, { window: s === season ? win : 'season', settled: settled && files[s].in_progress, customs })
    return out
  }, [files, win, settled, customs, season, E.stats])

  // rows: { s, i, d } over every season in range, filtered
  const cohortBySeason = useMemo(() => {
    const out = {}
    if (!ready) return out
    for (const s of seasonsIn) out[s] = filterRows(files[s], filters)
    return out
  }, [ready, files, seasonsIn.join(), JSON.stringify(filters)]) // eslint-disable-line react-hooks/exhaustive-deps

  const fmtOf = (k) => { const s = byKey.get(k); return (v, p) => fmt(s ? s.unit : 'num1', v, p) }
  const pctOf = (s, k, i) => rankers[s] ? rankers[s].pct(k, i, basis, cohortBySeason[s]) : null
  const valOf = (s, k, i) => { const c = rankers[s] && rankers[s].values(k); return c ? c[i] : null }

  const ranked = useMemo(() => {
    if (!ready) return []
    const st0 = byKey.get(rank)
    const lower = st0 && st0.lower
    const out = []
    for (const s of seasonsIn) {
      const col = rankers[s] && rankers[s].values(rank)
      if (!col) continue
      const by = rankers[s].order(rank)
      for (const i of cohortBySeason[s]) if (!miss(col[i])) out.push({ s, i, v: col[i], o: by[i] })
    }
    out.sort((a, b) => (lower ? a.o - b.o : b.o - a.o))
    return out
  }, [ready, rankers, cohortBySeason, rank]) // eslint-disable-line react-hooks/exhaustive-deps
  // what the table, the bars, the CSV and the share image list; the other charts keep the best end in `ranked`
  const listed = useMemo(() => listOrder(ranked, flip), [ranked, flip])
  const ends = endWords(byKey.get(rank))

  const teams = useMemo(() => {
    const d = files[season]
    return d ? [...new Set(d.team.filter(Boolean))].sort() : []
  }, [files, season])
  const confs = useMemo(() => {
    const d = files[season]
    return d && d.conf ? [...new Set(d.conf.filter(Boolean))].sort() : []
  }, [files, season])

  const roleSaid = ready ? roleLine(files, seasonsIn, filters) : ''
  const poolLine = (() => {
    const posWord = filters.pos !== 'All' ? (E.posNoun[filters.pos] || filters.pos) : null
    const when = multi ? `${multi} to ${season}, each season against its own` : sLab(season)
    const whenW = E.poolWhen === false && !multi ? '' : `, ${when}`
    const b = basis === 'league' ? `${E.pool}` : basis === 'pos' ? (posReq ? `qualified ${E.posNoun[curPos] || curPos}` : `qualified ${plural(E.noun)} in the same ${(E.posWord || 'position').toLowerCase()}`) : `the ${ranked.length.toLocaleString()} ${plural(E.noun)} that match your filters`
    const winW = win !== 'season' ? `, ${E.windowLabels[win]}` : ''
    const settleW = canSettle(files[season]) && settled && win === 'season' ? '. Season in progress: small samples ranked where they are likely to settle (◆)' : ''
    if (isRoll) return `Each point is a window of a player's last ${rN} ${rWin[1]}${rWin[0] === 'fga' ? ' (field-goal attempts)' : ''}, ${rollSeasons.length > 1 ? rollSeasons[0] + ' to ' + rollSeasons[rollSeasons.length - 1] : sLab(season)}. Values are totals over the window. Hot and cold are his best and worst fifth of his own windows.`
    return `Percentiles vs ${b}${whenW}${winW}${posWord && basis !== 'cohort' && !posReq ? `. Showing ${posWord}` : ''}${roleSaid ? '. ' + roleSaid : ''}${everyone ? '. Everyone with a salary is listed, however little he has played' : settleW}${byKey.get(rank) && byKey.get(rank).say ? `. ${byKey.get(rank).say}` : ''}.`
  })()

  const [picker, setPicker] = useState(null) // 'rank' | 'col' | 'x' | 'y'
  const [builder, setBuilder] = useState(st.mk ? {} : null)
  useEffect(() => { if (st.mk) set({ mk: null }) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const nFilters = [st.s0, st.tm, st.cf, filters.role, st.w, st.mpg, st.amin, st.amax, st.xmin, st.xmax, st.all, st.q, st.raw, st.d].filter(Boolean).length
  const [more, setMore] = useState(false)
  const [shareMsg, setShareMsg] = useState('')
  const [full, setFull] = useState(false)
  const chartRef = useRef(null)
  const shareRef = useRef(null) // the leaderboard's rows for the share image
  const shareChartRef = useRef(null) // the scatter, drawn again at the share image's shape
  const [boxRef, boxW] = useWidth()
  const narrow = boxW > 0 && boxW < 640

  const rollThrough = isRoll && rollIndex && rollIndex.info && rollIndex.info[season] ? rollIndex.info[season].through : null
  const throughW = rollThrough ? `Games through ${rollThrough}.` : files[season] && files[season].through ? `Data through ${files[season].through}.` : ''

  const pick = (row) => { if (E.link) window.location.href = E.link.replace('{id}', encodeURIComponent(row.id)).replace('{season}', encodeURIComponent(row.season || season)) }

  const copyLink = () => {
    if (navigator.clipboard) navigator.clipboard.writeText(window.location.href).then(() => { setShareMsg('Link copied'); setTimeout(() => setShareMsg(''), 1600) }, () => {})
  }

  const rowInfo = (r) => {
    const d = files[r.s]
    // bubble size in the full-screen scatter: minutes where the file has them, else games
    const size = d.min && !miss(d.min[r.i]) ? d.min[r.i] : d.gp && !miss(d.gp[r.i]) && !(d.min && d.min.some((x) => !miss(x))) ? d.gp[r.i] : null
    return { id: d.id[r.i], name: d.name[r.i], team: d.team[r.i], pos: d.pos[r.i], q: d.q[r.i], season: r.s, out: !!(d.out && d.out.includes(r.i)), size, img: faceOf(E, d, r.i), role: filters.role ? roleTag(d, r.i) : null }
  }

  const csv = () => {
    const ks = [rank, ...cols]
    const head = ['Rank', 'Name', 'Team', 'Position', 'Season', ...ks.flatMap((k) => [byKey.get(k).label, byKey.get(k).label + ' percentile'])]
    const body = listed.map((r) => { const p = rowInfo(r); return [r.n, p.name, p.team, p.pos, r.s, ...ks.flatMap((k) => { const v = valOf(r.s, k, r.i); return [csvNumber(byKey.get(k).unit, v), pctOf(r.s, k, r.i) ?? ''] })] })
    const blob = new Blob([toCSV(head, body)], { type: 'text/csv' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `wce-lab-${sport}-${byKey.get(rank).label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${season}.csv`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  }

  const roleT = { b: ' off the bench', s: ' among starters' }[filters.role] || ''
  const title = st.t || (mode === 'lb' ? (flip ? `${byKey.get(rank).label}${roleT}, ${ends[1].toLowerCase()}` : `${byKey.get(rank).label} leaders${roleT}`) : chartTitle())
  function chartTitle() {
    const x = byKey.get(xk), y = byKey.get(yk)
    if (ct === 'scatter') { const hit = E.charts.find((c) => c[0] === x.key && c[1] === y.key); return hit ? hit[2] : `${y.label} against ${x.label}` }
    if (ct === 'bars' && flip) return `${byKey.get(rank).label}, ${ends[1].toLowerCase()}`
    if (ct === 'bars') return `Who leads in ${byKey.get(rank).label.toLowerCase()}?`
    if (ct === 'swarm') return `Where everyone sits in ${byKey.get(rank).label.toLowerCase()}`
    if (ct === 'dumbbell') return `Who moved most in ${byKey.get(rank).label.toLowerCase()}?`
    if (ct === 'roll') return `${rollLabel}, rolling ${rN} ${rWin[1]}`
    return `${byKey.get(rank).label} over time`
  }
  const posLegend = !posReq && E.positions && E.positions.every((p) => POS_COLORS[p])

  // how: 'share' opens the phone's share sheet (its Save Image puts the picture in Photos); 'save'
  // downloads the PNG; 'copy' puts it on the clipboard to paste into a post or a message. A laptop
  // never gets the share sheet: macOS's is a fixed popover with no Save in it (Adam, Dec 18 2026).
  const share = async (size, how = 'share') => {
    setShareMsg(how === 'copy' ? 'Copying image…' : 'Making image…')
    try {
      const sub = poolLine.replace(/\.$/, '')
      let body
      const nRows = Math.min(topN, size === 'x' ? 10 : size === 'ig' ? 14 : 10)
      let cleanup = null
      if (mode === 'chart') {
        let svg = chartRef.current
        if (ct === 'scatter' && shareChartRef.current) {
          // the plot area each size leaves, at a scale where the labels read like the page's
          const [w, h] = { x: [1472, 560], ig: [968, 860], sq: [968, 600] }[size] || [1472, 560]
          const host = document.createElement('div')
          host.style.cssText = `position:fixed;left:-100000px;top:0;width:${Math.round(w / 1.3)}px`
          document.body.appendChild(host)
          const root = createRoot(host)
          flushSync(() => root.render(shareChartRef.current(Math.round(w / 1.3), Math.round(h / 1.3))))
          svg = host.querySelector('svg.lab-svg') || svg
          cleanup = () => { root.unmount(); host.remove() }
        }
        body = { kind: 'svg', svg, legend: ct === 'scatter' && posLegend ? Object.entries(POS_COLORS).filter(([p]) => E.positions.includes(p)) : null }
      }
      else if (shareRef.current) body = shareRef.current(nRows)
      else throw new Error('no table')
      body.product = E.product || meta.product
      const made = renderShare({ size, title, sub, body, foot: `${meta.product} · ${throughW || season}` }).finally(() => { if (cleanup) cleanup() })
      if (how === 'copy') {
        // Safari only lets a page write the clipboard inside the click, so the item is handed over
        // now, with the picture still being drawn
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': made })])
        setShareMsg('Image copied')
        setTimeout(() => setShareMsg(''), 2000)
        return
      }
      const blob = await made
      const name = `wce-lab-${sport}-${size}.png`
      const file = new File([blob], name, { type: 'image/png' })
      if (how === 'share' && navigator.canShare && navigator.canShare({ files: [file] })) { try { await navigator.share({ files: [file], title }); setShareMsg(''); return } catch (e) { if (e && e.name === 'AbortError') { setShareMsg(''); return } } }
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000)
      setShareMsg('Image saved')
    } catch (e) {
      console.error(e)
      setShareMsg(how === 'copy' ? 'Could not copy the image' : 'Could not make the image')
    }
    setTimeout(() => setShareMsg(''), 2000)
  }

  // Popular right now: count this view once a visit, after the reader has looked at it for a few
  // seconds. Only published stats (never a reader's own formula) and never the untouched default.
  const viewId = (() => {
    if (isRoll || (flip && (mode === 'lb' || ct === 'bars'))) return null // a popular view opens best first
    const m = mode === 'lb' ? 'lb' : ct === 'scatter' ? 'sc' : ct
    const a = scatter ? yk : rank, b = scatter ? xk : ''
    if (/^my\d/.test(a) || /^my\d/.test(b)) return null
    const pos = curPos !== 'All' ? curPos : ''
    const isDefault = (mode === 'lb' && a === E.defaults.rank) || (scatter && E.charts[0] && a === E.charts[0][1] && b === E.charts[0][0])
    if (isDefault && (!pos || (posReq && pos === E0.defaults.pos))) return null
    return [sport, entity, m, a, b, pos].join('.')
  })()
  useEffect(() => {
    if (!viewId || !ready) return
    let seen = []
    try { seen = JSON.parse(sessionStorage.getItem('labViews') || '[]') } catch { /* private mode */ }
    if (seen.includes(viewId)) return
    const t = setTimeout(() => {
      fetch('/api/trending', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ns: 'lab', id: viewId }) }).catch(() => {})
      try { sessionStorage.setItem('labViews', JSON.stringify([...seen, viewId].slice(-50))) } catch { /* private mode */ }
    }, 4000)
    return () => clearTimeout(t)
  }, [viewId, ready])

  const statTok = (k, which) => (
    <button type="button" className="lab-tok hot" onClick={() => setPicker(which)}>{byKey.get(k).label}</button>
  )
  const basisWord = (k, l) => (k === 'league' ? (E.bases ? l.charAt(0).toLowerCase() + l.slice(1) : `all ${plural(E.noun)}`) : k === 'pos' ? `their ${(E.posWord || 'position').toLowerCase()}` : k === 'cohort' ? 'your filtered group' : l)
  const entityTok = entityKeys.length > 1
    ? <SelTok value={entity} onChange={(v) => set({ e: v, r: null, c: null, pos: null, x: null, y: null, ro: null }, true)} options={entityKeys.map((k) => [k, meta.entities[k].label])} />
    : <span className="lab-tok static">{E.label}</span>
  const seasonTok = <SelTok value={season} onChange={(v) => set({ s: v, s0: multi && multi < v ? multi : null, tm: null })} options={E.seasons.map((s) => [s, sLab(s) + (E.info[s] && E.info[s].in_progress ? ' (in progress)' : '')])} label={sLab(season)} />
  const basisTok = <SelTok value={basis} onChange={(v) => set({ b: v === home ? null : v })} options={bases.map(([k, l]) => [k, basisWord(k, l)])} />
  const ideaList = mode === 'lb' ? E.presets : E.charts.map((c) => ({ name: c[2], x: c[0], y: c[1] }))
  const ideaOn = (p) => (mode === 'lb'
    ? flip === !!p.rev && p.rank === rank && (p.pos || 'All') === (posReq ? p.pos || curPos : curPos) && (p.ageMax || null) === toNum(st.amax) && (p.min || null) === toNum(st.mpg)
    : scatter && p.x === xk && p.y === yk)

  return (
    <div className="lab-body" ref={boxRef}>
      <div className="lab-query" aria-label="What to show">
        {mode === 'lb' && <>Rank {entityTok} in {seasonTok} by {statTok(rank, 'rank')} compared with {basisTok}</>}
        {scatter && <>Plot {entityTok} in {seasonTok}: {statTok(yk, 'y')} against {statTok(xk, 'x')}
          <button type="button" className="lab-iconbtn" aria-label="Swap the axes" title="Swap the axes" onClick={() => set({ x: yk, y: xk })}><Icon n="swap" /></button></>}
        {mode === 'chart' && !scatter && !isRoll && <>Chart {entityTok} in {seasonTok}: {statTok(rank, 'rank')} compared with {basisTok}</>}
        {isRoll && <>Roll {entityTok} in {seasonTok}: <SelTok value={rStat.key} onChange={(v) => set({ rs: v === rollStats[0].key ? null : v, t: null })} options={rollStats.map((x) => [x.key, x.label, ROLL_GROUP_NAMES[x.group]])} />
          {rStat.kind === 'count' && rStat.per !== false
            ? <SelTok value={rPer} onChange={(v) => set({ rp: v === 'g' ? null : v, t: null })} options={[['g', 'a game'], ['36', 'per 36 minutes'], ['100', 'per 100 possessions']]} />
            : rStat.kind === 'count' ? ' a game' : ''}
          {' '}over each player's last <input className="lab-tok num" type="number" min="1" aria-label="Window size" value={st.rn || rN} onChange={(e) => set({ rn: e.target.value || null, t: null })} />
          <SelTok value={rWin[0]} onChange={(v) => set({ rw: v === 'g' ? null : v, rn: null, t: null })} options={ROLL_WINDOWS.map((w) => [w[0], w[1]])} /></>}
      </div>

      {ideaList.length > 0 && !isRoll && (
        <div className="lab-ideas">
          <span>Ideas:</span>
          {ideaList.map((p) => (
            <button key={p.name} type="button" className={'lab-idea' + (ideaOn(p) ? ' on' : '')} onClick={() => {
              if (mode === 'lb') set({ r: p.rank, c: p.cols, pos: p.pos || null, amax: p.ageMax || null, mpg: p.min || null, rev: p.rev ? '1' : null, t: null })
              else set({ ct: null, x: p.x, y: p.y, t: null })
            }}>{p.name}</button>
          ))}
        </div>
      )}

      {customs.length > 0 && (
        <div className="lab-customs">
          <span className="lab-customs-l">Your stats:</span>
          {customs.map((c, i) => (
            <span key={c.key} className="lab-custom">
              <Icon n="spark" />
              <button type="button" className="lab-linkbtn" onClick={() => set({ r: c.key })}><b>{c.name}</b></button>
              <span className="lab-faint">{c.kind === 'blend' ? c.parts.map((p) => `${p.w}× ${(byKey.get(p.key) || {}).label}`).join(' + ') : c.expr}</span>
              <button type="button" className="lab-x" aria-label={'Edit ' + c.name} onClick={() => setBuilder({ ...c, idx: i })}>edit</button>
              <button type="button" className="lab-x" aria-label={'Remove ' + c.name} onClick={() => set({ cx: withIds(st.cx).filter((_, j) => j !== i), r: rank === c.key ? null : rank, c: cols.filter((k) => k !== c.key), ...(st.x === c.key ? { x: null } : {}), ...(st.y === c.key ? { y: null } : {}) })}><Icon n="x" /></button>
            </span>
          ))}
        </div>
      )}

      <section className="lab-card">
        {mode === 'chart' && (
          <div className="lab-ctabs" role="tablist" aria-label="Chart type">
            {types.map(([k, l, sub]) => (
              <button key={k} role="tab" aria-selected={ct === k} type="button" title={sub.replace('{Nouns}', cap(plural(E.noun)))} className={ct === k ? 'on' : ''} onClick={() => set({ ct: k === 'scatter' ? null : k, t: null })}>
                <Icon n={{ scatter: 'dots', bars: 'bars', swarm: 'dist', dumbbell: 'dumb', trend: 'line', roll: 'wave' }[k]} />{l}
              </button>
            ))}
            {ct === 'scatter' && posLegend && <span className="lab-poslg">{E.positions.map((p) => <span key={p}><i style={{ background: POS_COLORS[p] }} />{E.posLabels ? E.posLabels[p] : p}</span>)}</span>}
          </div>
        )}
        <div className="lab-cardh">
          <div className="lab-cardt">
            <EditTitle value={title} onChange={(v) => set({ t: v || null })} />
            <p className="lab-pool">{poolLine} {throughW}</p>
          </div>
          <div className="lab-tools">
            {E.positions && (
              <SelBtn label={E.posWord || 'Position'} value={filters.pos} onChange={(v) => set({ pos: v === 'All' ? null : v, ...(posReq ? { r: null, c: null, x: null, y: null, hl: null } : {}) })}
                options={[...(posReq ? [] : [['All', 'All']]), ...E.positions.map((p) => [p, E.posLabels ? E.posLabels[p] : p])]} />
            )}
            {mode === 'lb' && <SelBtn label="Show" value={st.n === 'all' ? 'all' : String(topN)} onChange={(v) => set({ n: v === '25' ? null : v })} options={[...['10', '25', '50', '100'].map((n) => [n, `${flip ? 'Bottom' : 'Top'} ${n}`]), ['all', 'Everyone']]} />}
            {(mode === 'lb' || ct === 'bars') && <SelBtn label="Order" value={flip ? '1' : '0'} onChange={(v) => set({ rev: v === '1' ? '1' : null })} options={[['0', ends[0]], ['1', ends[1]]]} />}
            <button type="button" className={'lab-btn' + (more ? ' on' : '')} aria-expanded={more} onClick={() => setMore(!more)}><Icon n="filter" />Filters{nFilters > 0 && <em className="lab-count">{nFilters}</em>}</button>
            <button type="button" className="lab-btn mine" disabled={customs.length >= MAX_CUSTOMS} title={customs.length >= MAX_CUSTOMS ? `You have ${MAX_CUSTOMS}, the most one link holds. Remove one to invent another.` : undefined} onClick={() => setBuilder({})}><Icon n="spark" />Invent a stat</button>
            {scatter && <button type="button" className="lab-btn" onClick={() => setFull(true)}><Icon n="full" />Full screen</button>}
            <ShareMenu onPick={share} onCopy={copyLink} onCsv={mode === 'lb' ? csv : null} />
            {shareMsg && <span className="lab-msg" role="status">{shareMsg}</span>}
          </div>
        </div>

        {more && (
          <div className="lab-drawer">
            {!E.noRange && <Field label="Seasons">
              <select value={multi || ''} onChange={(e) => set({ s0: e.target.value || null, w: null })}>
                <option value="">{sLab(season)} only</option>
                {E.seasons.filter((s) => s < season).slice(0, 29).map((s) => <option key={s} value={s}>{s} to {season}</option>)}
              </select>
            </Field>}
            <Field label="Find"><input type="search" placeholder="Name or team" value={filters.search} onChange={(e) => set({ q: e.target.value || null })} /></Field>
            {E.filters.includes('team') && (
              <Field label="Team"><select value={filters.team} onChange={(e) => set({ tm: e.target.value || null })}><option value="">All teams</option>{teams.map((t) => <option key={t}>{t}</option>)}</select></Field>
            )}
            {E.filters.includes('conf') && confs.length > 0 && (
              <Field label={E.confLabel || 'Conference'}><select value={filters.conf} onChange={(e) => set({ cf: e.target.value || null })}><option value="">All</option>{confs.map((t) => <option key={t}>{t}</option>)}</select></Field>
            )}
            {canRole && (
              // a div, not Field: a tap on a label's words presses its first button, which would clear the choice
              <div className="lab-field">
                <span>Role</span>
                {(filters.role || multi || !files[season] || files[season].role) && (
                  <span className="lab-seg sm" role="group" aria-label="Starters or bench">
                    {ROLES.map(([k, l]) => <button key={k} type="button" aria-pressed={filters.role === k} className={filters.role === k ? 'on' : ''} onClick={() => set({ ro: k || null })}>{l}</button>)}
                  </span>
                )}
                {!multi && files[season] && !files[season].role && <small className="lab-rolewhy">{files[season].roleWhy || 'Starts are not on file for this season.'}</small>}
              </div>
            )}
            {E.filters.includes('window') && E.windows && E.windows.length > 0 && (
              <Field label="Form window">
                <select value={win} disabled={season !== E.seasons[0] || !!multi} onChange={(e) => set({ w: e.target.value === 'season' ? null : e.target.value })}>
                  <option value="season">Full season</option>{E.windows.map((w) => <option key={w} value={w}>{E.windowLabels[w]}</option>)}
                </select>
              </Field>
            )}
            {E.minStat && <Field label={E.minStat.label}><input type="number" min="0" value={st.mpg || ''} onChange={(e) => set({ mpg: e.target.value || null })} /></Field>}
            {E.filters.includes('age') && <Field label="Age"><span className="lab-pair"><input type="number" placeholder="min" value={st.amin || ''} onChange={(e) => set({ amin: e.target.value || null })} /><input type="number" placeholder="max" value={st.amax || ''} onChange={(e) => set({ amax: e.target.value || null })} /></span></Field>}
            {E.filters.includes('exp') && <Field label={E.expLabel || 'Years in league'}><span className="lab-pair"><input type="number" placeholder="min" value={st.xmin || ''} onChange={(e) => set({ xmin: e.target.value || null })} /><input type="number" placeholder="max" value={st.xmax || ''} onChange={(e) => set({ xmax: e.target.value || null })} /></span></Field>}
            {mode === 'lb' && (
              <Field label="Cells show">
                <span className="lab-seg sm" role="group" aria-label="Display">
                  <button type="button" className={display === 'value' ? 'on' : ''} onClick={() => set({ d: null })}>Values</button>
                  <button type="button" className={display === 'pct' ? 'on' : ''} onClick={() => set({ d: 'pct' })}>Percentiles</button>
                </span>
              </Field>
            )}
            {canSettle(files[season]) && win === 'season' && (
              <Field label="Small samples">
                <span className="lab-seg sm" role="group" aria-label="Settled or raw">
                  <button type="button" className={settled ? 'on' : ''} onClick={() => set({ raw: null })}>Settled</button>
                  <button type="button" className={!settled ? 'on' : ''} onClick={() => set({ raw: '1' })}>Raw</button>
                </span>
              </Field>
            )}
            {!everyone && <label className="lab-check"><input type="checkbox" checked={!filters.qualOnly} onChange={(e) => set({ all: e.target.checked ? '1' : null })} /> Include {E.label.toLowerCase()} under the qualifying bar</label>}
            {nFilters > 0 && <button type="button" className="lab-linkbtn" onClick={() => set({ s0: null, tm: null, cf: null, ro: null, w: null, mpg: null, amin: null, amax: null, xmin: null, xmax: null, all: null, q: null, raw: null, d: null })}>Clear filters</button>}
          </div>
        )}

        {loadErr && <p className="lab-error">Could not load a season ({loadErr}).</p>}
        {!ready && !loadErr && <Loading kind={mode === 'lb' ? 'rows' : 'chart'} label={`Loading ${need.join(', ')}`} />}
        {ready && mode === 'lb' && (
          <Table {...{ home, E, files, ranked: listed, flip, ends, rank, cols, byKey, topN, display, pctOf, valOf, fmtOf, rowInfo, multi, season, sport, entity, win, narrow, shareRef }}
            onSort={(k) => set({ r: k, c: [rank, ...cols.filter((x) => x !== k)].slice(0, MAX_COLS) })}
            onFlip={() => set({ rev: flip ? null : '1' })}
            onRemove={(k) => set({ c: cols.filter((x) => x !== k) })}
            onAdd={() => setPicker('col')} onPick={pick} onAll={() => set({ n: 'all' })} />
        )}
        {ready && mode === 'chart' && (
          <ChartView {...{ home, posOnly: posReq ? curPos : null, E, st, set, files, ranked, listed, flip, rank, byKey, pctOf, valOf, fmtOf, rowInfo, season, multi, sport, entity, chartRef, cohortBySeason, rankers, title, poolLine, ct, xk, yk, full, setFull, shareChartRef }} roll={isRoll ? { stat: rStat, win: rWin, n: rN, per: rPer, index: rollIndex, seasons: rollSeasons, span: rollSpan } : null} onPick={pick} />
        )}
      </section>

      {!isRoll && (scatter ? [xk, yk] : [rank]).filter((k, j, a) => k && a.indexOf(k) === j).map((k) => <StatGuide key={k} stat={byKey.get(k)} season={season} E={E} />)}
      {isRoll && <RollGuide stat={rStat} per={rPer} win={rWin} n={rN} index={rollIndex} />}
      {isRoll && <p className="lab-foot">Per-game box scores from the WCE Data Room (nba.player_games, from NBA.com box scores), checked game for game against the games and minutes on the {E.product || meta.product} cards before they are published. Rolling charts cover {rollIndex && rollIndex.seasons && rollIndex.seasons.length ? rollIndex.seasons[rollIndex.seasons.length - 1] + ' to ' + rollIndex.seasons[0] : 'recent seasons'}, regular season only. A window always holds whole games. Not a Savant percentile: there is no per-game Savant value.</p>}
      {!isRoll && <p className="lab-foot">{E.product || meta.product} data. {E.qualify} Source: {E.source || meta.source} Every value here is the one on the {E.product || meta.product} cards; percentiles use the same rule as the cards. A blank is not tracked or not available, never zero. Hatched bars and outlined percentile tags are under the stat's settle point.</p>}

      {picker && (
        <StatPicker stats={statList} E={E} season={season} current={picker === 'x' ? xk : picker === 'y' ? yk : picker === 'rank' ? rank : null}
          title={picker === 'col' ? 'Add a column' : picker === 'x' ? 'Across (x axis)' : picker === 'y' ? 'Up (y axis)' : mode === 'lb' ? 'Rank by' : 'Chart'}
          onClose={() => setPicker(null)}
          onPick={(k) => {
            if (picker === 'rank') set({ r: k })
            else if (picker === 'col') set({ c: [...cols.filter((x) => x !== k), k].slice(0, MAX_COLS) })
            else set({ [picker]: k })
            setPicker(null)
          }} />
      )}
      {builder && (
        <CustomBuilder init={builder} stats={E.stats} posOnly={posReq}
          onClose={() => setBuilder(null)}
          onSave={(c) => {
            const clean = c.kind === 'blend' ? { name: c.name, kind: 'blend', pool: c.pool, parts: c.parts } : { name: c.name, kind: 'formula', expr: c.expr }
            const saved = saveCustom(st.cx, clean, builder.idx)
            if (saved) set({ cx: saved.cx, r: saved.key, m: null })
            setBuilder(null)
          }} />
      )}
    </div>
  )
}

// a native select drawn as a token in the sentence
function SelTok({ value, onChange, options, label }) {
  const cur = options.find((o) => o[0] === value)
  return (
    <span className="lab-tok">
      {label || (cur ? cur[1] : value)}
      <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={label || (cur ? cur[1] : value)}>
        {options.some((o) => o[2])
          ? [...new Set(options.map((o) => o[2]))].map((g) => <optgroup key={g} label={g}>{options.filter((o) => o[2] === g).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</optgroup>)
          : options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
    </span>
  )
}
// a native select drawn as a small toolbar button: "Position  All"
function SelBtn({ label, value, onChange, options }) {
  const cur = options.find((o) => o[0] === value)
  return (
    <span className="lab-btn sel">
      <em>{label}</em>{cur ? cur[1] : value}
      <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}>
        {options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
    </span>
  )
}

function Field({ label, children }) {
  return <label className="lab-field"><span>{label}</span>{children}</label>
}

const SIZES = [['x', 'Image for X (1600×900)'], ['ig', 'Image for Instagram (1080×1350)'], ['sq', 'Square image (1080×1080)']]

function ShareMenu({ onPick, onCopy, onCsv }) {
  const [open, setOpen] = useState(false)
  // a phone or tablet shares through its own sheet; a laptop saves the file (a fine pointer means a mouse or trackpad)
  const phone = typeof window !== 'undefined' && !!navigator.share && !window.matchMedia('(hover: hover) and (pointer: fine)').matches
  const canCopy = typeof window !== 'undefined' && !!(navigator.clipboard && navigator.clipboard.write && window.ClipboardItem)
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return
    const off = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('pointerdown', off)
    return () => document.removeEventListener('pointerdown', off)
  }, [open])
  const go = (f) => () => { setOpen(false); f() }
  return (
    <span className="lab-sharewrap" ref={ref}>
      <button type="button" className={"lab-btn" + (open ? " on" : "")} aria-expanded={open} onClick={() => setOpen(!open)}><Icon n="share" />Share</button>
      {open && (
        <span className="lab-menu" role="menu">
          {SIZES.map(([k, l]) => (
            <span key={k} className="lab-menurow">
              <button type="button" role="menuitem" onClick={go(() => onPick(k, phone ? 'share' : 'save'))}>{phone ? l : `Save ${l[0].toLowerCase()}${l.slice(1)}`}</button>
              {canCopy && <button type="button" role="menuitem" className="lab-menuside" aria-label={`Copy ${l}`} onClick={go(() => onPick(k, 'copy'))}>Copy</button>}
            </span>
          ))}
          {phone && <span className="lab-menunote">To keep one in Photos, pick Save Image.</span>}
          <button type="button" role="menuitem" onClick={go(onCopy)}>Copy link</button>
          {onCsv && <button type="button" role="menuitem" onClick={go(onCsv)}>Download CSV (every row)</button>}
        </span>
      )}
    </span>
  )
}

const BAR_W = 190 // the ranked column's bar, .lab-mb in lab.css

// ---- the table ---------------------------------------------------------------------------

function Table({ home, E, files, ranked, flip, ends, rank, cols, byKey, topN, display, pctOf, valOf, fmtOf, rowInfo, multi, season, sport, entity, win, narrow, onSort, onFlip, onRemove, onAdd, onPick, onAll, shareRef }) {
  const keys = [rank, ...cols]
  const top = ranked.slice(0, topN)
  const d0 = files[season]
  // Five-season trend of the rank stat (single season): the previous four seasons load quietly
  // after the table.
  const [hist, setHist] = useState({})
  const prev = useMemo(() => { const i = E.seasons.indexOf(season); return multi ? [] : E.seasons.slice(i + 1, i + 5).reverse() }, [season, multi, E.seasons])
  const custom = byKey.get(rank) && byKey.get(rank).custom
  useEffect(() => {
    if (custom || !prev.length) return
    let live = true
    const more = moreFor(E, [rank])
    Promise.all(prev.map((s) => loadSeason(sport, entity, s, more).catch(() => null))).then((arr) => {
      if (!live) return
      const out = {}
      arr.forEach((d, j) => { if (d) out[prev[j]] = { d, r: makeRanker(d, E.stats, {}) } })
      setHist(out)
    })
    return () => { live = false }
  }, [prev.join(), sport, entity, custom, moreFor(E, [rank])]) // eslint-disable-line react-hooks/exhaustive-deps
  const histIdx = useMemo(() => Object.fromEntries(Object.entries(hist).map(([s, h]) => [s, rowFinder(h.d)])), [hist])
  const spark = (id, pos) => {
    if (custom) return null
    const pts = prev.map((s) => { const h = hist[s]; if (!h) return null; const i = histIdx[s](id, pos); return i == null ? null : h.r.pct(rank, i, home) })
    const i0 = d0 ? d0.id.findIndex((x, k) => x === id && d0.pos[k] === pos) : -1
    pts.push(i0 >= 0 ? makeRankerCache(files[season], E.stats).pct(rank, i0, home) : null)
    return pts
  }
  const [open, setOpen] = useState(null) // phone: the row whose other stats are showing

  if (!top.length) return <p className="lab-empty">Nobody matches these filters.</p>
  const notTracked = (k) => { const s = byKey.get(k); return s && !s.custom && !trackedIn(s, multi || season) ? `${s.label} starts in ${s.since}` : null }
  const withheld = (k) => d0 && d0.wh && d0.wh[k]
  const lows = {}
  const lowOf = (s, k) => { const id = s + k; if (!lows[id]) lows[id] = lowSet(files[s], k, s === season ? win : 'season'); return lows[id] }
  const sparkOn = !E.noRange && !multi && !custom && prev.length > 0
  const rs = byKey.get(rank)
  // the ranked column's bar: length by percentile, colour by percentile (grey for context stats)
  const cellOf = (r, k) => {
    const s = byKey.get(k)
    const v = valOf(r.s, k, r.i)
    if (miss(v)) return { miss: true, why: notTracked(k) || withheld(k) || 'No value' }
    const pc = pctOf(r.s, k, r.i)
    const low = !s.custom && lowOf(r.s, k).has(r.i)
    const est = files[r.s].in_progress && files[r.s].est && files[r.s].est[k] && !miss(files[r.s].est[k][r.i]) && win === 'season'
    return { v, pc, low, est, ctx: !!s.ctx, text: display === 'pct' ? (pc == null ? '—' : String(pc)) : fmtOf(k)(v, pc) }
  }
  // what the share image draws: the same rows, cells and trend lines as this table
  if (shareRef) {
    shareRef.current = (n) => ({
      kind: 'table', noun: cap(E.noun), faceKind: E.faceKind, pctOnly: display === 'pct',
      head: keys.map((k) => byKey.get(k).label), spark: sparkOn ? `Last ${prev.length + 1} yrs` : null,
      rows: ranked.slice(0, n).map((r) => {
        const p = rowInfo(r)
        return { n: r.n, name: p.name, sub: [p.team, p.pos, multi ? r.s : null].filter(Boolean).join(' · '), img: p.img, spark: sparkOn ? spark(p.id, p.pos) : null, cells: keys.map((k) => cellOf(r, k)) }
      }),
    })
  }
  // a small sample: the same colour as an outline, so the number stays readable
  const tag = (c) => c.pc == null ? null : <span className={'lab-pc' + (c.low ? ' low' : '')} style={c.low ? { color: c.ctx ? '#71717A' : colorAt(c.pc), boxShadow: `inset 0 0 0 1.5px ${c.ctx ? '#A1A1AA' : colorAt(c.pc)}` } : { background: c.ctx ? '#A1A1AA' : colorAt(c.pc) }} title={`${ordinal(c.pc)} percentile${c.low ? ', small sample' : ''}${c.ctx ? ' (context: how much, not how good)' : ''}`}>{c.pc}</span>
  const foot = (
    <div className="lab-tfoot">
      <span>Showing {top.length.toLocaleString()} of {ranked.length.toLocaleString()}{narrow ? '' : ' · small tags are percentiles'}{files[season] && canSettle(files[season]) ? ' · ◆ small sample, shown where it is likely to settle' : ''}</span>
      <span className="lab-ramp"><em>Low</em><i /><em>High</em></span>
      {ranked.length > top.length && <button type="button" className="lab-linkbtn" onClick={onAll}>Show all {ranked.length.toLocaleString()}</button>}
    </div>
  )

  if (narrow) {
    // room for the longest place on show (438 when the list starts at the bottom)
    const placeW = Math.max(18, 8 * String(Math.max(top[0].n, top[top.length - 1].n)).length)
    return (
      <div className="lab-list">
        {top.map((r) => {
          const p = rowInfo(r)
          const c = cellOf(r, rank)
          const isOpen = open === p.id + r.s
          return (
            <div key={p.id + r.s} className={'lab-lrow' + (isOpen ? ' open' : '')}>
              <button type="button" className="lab-lmain" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : p.id + r.s)}>
                <span className="lab-rkn" style={{ width: placeW }}>{r.n}</span>
                <Face src={p.img} kind={E.faceKind} size={40} />
                <span className="lab-lwho">
                  <b>{p.name}</b>
                  <small>{[p.team, p.pos, multi ? r.s : null, p.role, p.out ? 'out for the season' : null].filter(Boolean).join(' · ')}</small>
                  {!c.miss && <span className="lab-lbar"><i style={{ width: (c.pc || 0) + '%', background: c.ctx ? '#A1A1AA' : colorAt(c.pc) }} /></span>}
                </span>
                <span className="lab-lval">
                  <b>{c.miss ? '—' : c.text}{c.est && <i className="lab-est">◆</i>}</b>
                  {!c.miss && c.pc != null && <small>{ordinal(c.pc)}</small>}
                </span>
              </button>
              {isOpen && (
                <div className="lab-ldetail">
                  {sparkOn && <div className="lab-ldrow"><span>{rs.label}, last {prev.length + 1} seasons</span><Spark pts={spark(p.id, p.pos) || []} /></div>}
                  {cols.map((k) => { const cc = cellOf(r, k); return <div key={k} className="lab-ldrow"><span>{byKey.get(k).label}</span><span className="lab-cellv">{cc.miss ? <span className="lab-na">—</span> : <>{cc.text}{cc.est && <i className="lab-est">◆</i>}{tag(cc)}</>}</span></div> })}
                  <div className="lab-ldrow"><button type="button" className="lab-linkbtn" onClick={onAdd}>+ Add a stat</button><button type="button" className="lab-linkbtn" onClick={() => onPick(p)}>Open the card</button></div>
                </div>
              )}
            </div>
          )
        })}
        {foot}
      </div>
    )
  }

  return (
    <div className="lab-tablewrap">
      <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true"><Defs /></svg>
      <table className="lab-table">
        <thead>
          <tr>
            <th className="lab-rk">#</th>
            <th className="lab-who">{cap(E.noun)}</th>
            {sparkOn && <th className="lab-sp" title={`${rs.label}, percentile, each of the last ${prev.length + 1} seasons he played`}>Last {prev.length + 1} yrs</th>}
            {keys.map((k, j) => {
              const s = byKey.get(k)
              const why = notTracked(k) || withheld(k)
              return (
                <th key={k} className={'lab-num' + (j === 0 ? ' main' : '')} aria-sort={j ? undefined : flip !== !!s.lower ? 'ascending' : 'descending'} title={(why ? why + '. ' : '') + (s.what || '') + (j ? '' : `\n\n${ends[flip ? 1 : 0]}. Click for ${ends[flip ? 0 : 1].toLowerCase()}.`)}>
                  <button type="button" onClick={() => (j ? onSort(k) : onFlip())} className="lab-thbtn">{s.label}{s.lower ? ' ↓' : ''}{j === 0 && <Icon n="swap" />}</button>
                  {j > 0 && <button type="button" className="lab-thx" aria-label={'Remove ' + s.label} onClick={() => onRemove(k)}><Icon n="x" /></button>}
                </th>
              )
            })}
            {cols.length < MAX_COLS && <th className="lab-add"><button type="button" onClick={onAdd}><Icon n="plus" />Stat</button></th>}
          </tr>
        </thead>
        <tbody>
          {top.map((r) => {
            const p = rowInfo(r)
            return (
              <tr key={p.id + r.s}>
                <td className="lab-rk">{r.n}</td>
                <td className="lab-who">
                  <button type="button" className="lab-name" onClick={() => onPick(p)}>
                    <Face src={p.img} kind={E.faceKind} size={36} />
                    <span><b>{p.name}</b><small>{[p.team, p.pos, multi ? r.s : null, p.role, p.out ? 'out for the season' : null, p.q ? null : 'under qualifying bar'].filter(Boolean).join(' · ')}</small></span>
                  </button>
                </td>
                {sparkOn && <td className="lab-sp"><Spark pts={spark(p.id, p.pos) || []} /></td>}
                {keys.map((k, j) => {
                  const c = cellOf(r, k)
                  if (c.miss) return <td key={k} className="lab-num"><span className="lab-na" title={c.why}>—</span></td>
                  if (j === 0) {
                    // a short bar can't hold its number: it goes beside the bar, in ink
                    const fill = Math.max(c.pc || 0, 16), out = (BAR_W * fill) / 100 < 20 + 8.5 * (c.text.length + (c.est ? 2 : 0))
                    return (
                      <td key={k} className="lab-num main">
                        <span className="lab-mbw" title={c.pc != null ? `${ordinal(c.pc)} percentile${c.low ? ', small sample' : ''}` : ''}>
                          <span className="lab-mb">
                            <i style={{ width: fill + '%', background: c.ctx ? '#A1A1AA' : colorAt(c.pc) }} />
                            {c.low && <i className="lab-hatch" style={{ width: fill + '%' }} />}
                            <b className={out ? 'out' : undefined} style={out ? { left: fill + '%' } : undefined}>{c.text}{c.est && <i className="lab-est" title="Still settling: ranked where it is likely to land">◆</i>}</b>
                          </span>
                          {c.pc != null && display !== 'pct' && <s>{ordinal(c.pc)}</s>}
                        </span>
                      </td>
                    )
                  }
                  return (
                    <td key={k} className="lab-num">
                      <span className="lab-cellv">{c.text}{c.est && <i className="lab-est" title="Still settling: ranked where it is likely to land">◆</i>}{display !== 'pct' && tag(c)}</span>
                    </td>
                  )
                })}
                {cols.length < MAX_COLS && <td />}
              </tr>
            )
          })}
        </tbody>
      </table>
      {foot}
    </div>
  )
}

const rankerCache = new WeakMap()
function makeRankerCache(d, stats) { if (!rankerCache.has(d)) rankerCache.set(d, makeRanker(d, stats, {})); return rankerCache.get(d) }

// A photo, or a plain silhouette (people) or shield (teams) where the row's own Savant page has
// none. Never initials.
export function Face({ src, kind = 'person', size = 36 }) {
  const [bad, setBad] = useState(false)
  useEffect(() => { setBad(false) }, [src])
  return (
    <span className={'lab-face' + (kind === 'team' ? ' team' : '')} style={{ width: size, height: size }} aria-hidden="true">
      {kind === 'team'
        ? <svg viewBox="0 0 40 40"><path d="M20 8l10 4v8c0 6-4.4 10.4-10 12-5.6-1.6-10-6-10-12v-8z" fill="#D4D4D8" /></svg>
        : <svg viewBox="0 0 40 40"><circle cx="20" cy="15.5" r="7" fill="#D4D4D8" /><path d="M6 40c1.5-8.5 7-13 14-13s12.5 4.5 14 13z" fill="#D4D4D8" /></svg>}
      {src && !bad && <img src={src} alt="" loading="lazy" decoding="async" onError={() => setBad(true)} />}
    </span>
  )
}

// ---- charts ------------------------------------------------------------------------------

function ChartView({ home, posOnly, E, st, set, files, ranked, listed, flip, rank, byKey, pctOf, valOf, fmtOf, rowInfo, season, multi, sport, entity, chartRef, onPick, rankers, cohortBySeason, title, poolLine, ct, xk, yk, full, setFull, shareChartRef, roll }) {
  // ranked bars grow as the reader scrolls: 60 rows, then 120 more each time the end comes into view
  const [barsN, setBarsN] = useState(60)
  const moreRef = useRef(null)
  useEffect(() => { setBarsN(60) }, [rank, season, ranked.length, flip])
  useEffect(() => {
    const el = moreRef.current
    if (!el) return
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setBarsN((n) => n + 120) }, { rootMargin: '600px 0px' })
    io.observe(el)
    return () => io.disconnect()
  })
  const hl = new Set(st.hl || [])
  const stat = (k) => ({ ...byKey.get(k), fmt: fmtOf(k) })
  const [q, setQ] = useState('')
  const [boxRef, boxW] = useWidth()
  const width = Math.max(280, Math.min(1180, boxW || 860))
  const narrow = width < 600
  if (shareChartRef) shareChartRef.current = null

  const cohortRows = useMemo(() => {
    const out = []
    for (const s of Object.keys(cohortBySeason)) for (const i of cohortBySeason[s]) out.push({ s, i })
    return out
  }, [cohortBySeason])

  const nameOf = (r) => { const p = rowInfo(r); return { ...p, short: short(p.name) + (multi ? ' ' + seasonTag(r.s) : ''), sub: [p.team, p.pos, multi ? r.s : null].filter(Boolean).join(' · ') } }

  let body = null
  if (ct === 'scatter') {
    const pts = cohortRows.map((r) => { const x = valOf(r.s, xk, r.i), y = valOf(r.s, yk, r.i); return miss(x) || miss(y) ? null : { ...nameOf(r), x, y } }).filter(Boolean)
    // the share image draws this same scatter again at the image's own shape
    if (shareChartRef) shareChartRef.current = (w, h) => <Scatter width={w} height={h} labelsN={12} pts={pts} xs={stat(xk)} ys={stat(yk)} xLabel={byKey.get(xk).label} yLabel={byKey.get(yk).label} highlight={hl} faceKind={E.faceKind} />
    body = <>
      <Scatter svgRef={chartRef} width={width} height={narrow ? Math.round(width * 1.05) : Math.round(width * 0.56)} labelsN={narrow ? 6 : 10} pts={pts} xs={stat(xk)} ys={stat(yk)} xLabel={byKey.get(xk).label} yLabel={byKey.get(yk).label} highlight={hl} onPick={onPick} faceKind={E.faceKind} />
      {full && pts.length > 0 && (
        <ZoomScatter pts={pts} xs={stat(xk)} ys={stat(yk)} xLabel={byKey.get(xk).label} yLabel={byKey.get(yk).label} highlight={hl}
          title={title} sub={poolLine} sizeLabel={E.sizeLabel || 'Minutes played'}
          faceUrl={(p) => p.img || null}
          onPick={onPick} onClose={() => setFull(false)} />
      )}
    </>
  } else if (ct === 'bars') {
    // every row, loaded in pages as the reader scrolls; the share image takes the first 25
    const low = lowSet(files[season], rank)
    const toRow = (r) => ({ ...nameOf(r), n: r.n, v: r.v, pct: byKey.get(rank).ctx ? null : pctOf(r.s, rank, r.i), low: (r.s === season ? low : lowSet(files[r.s], rank)).has(r.i), tag: [rowInfo(r).team, rowInfo(r).pos, multi ? r.s : null].filter(Boolean).join(' · ') })
    const rows = listed.slice(0, barsN).map(toRow)
    body = <>
      <Bars width={width} rows={rows} stat={stat(rank)} onPick={onPick} />
      <div style={{ position: 'absolute', left: -99999, top: 0, width }} aria-hidden="true">
        <Bars svgRef={chartRef} width={width} rows={rows.slice(0, 25)} stat={stat(rank)} />
      </div>
      {barsN < ranked.length
        ? <div ref={moreRef} className="lab-barsmore">Showing {barsN.toLocaleString()} of {ranked.length.toLocaleString()} · <button type="button" className="lab-linkbtn" onClick={() => setBarsN(ranked.length)}>show all</button></div>
        : ranked.length > 25 && <div className="lab-barsmore">All {ranked.length.toLocaleString()} shown</div>}
    </>
  } else if (ct === 'swarm') {
    const drawn = spread(ranked, 600)
    const pts = [...new Set([...ranked.slice(0, 5), ...ranked.filter((r) => hl.has(rowInfo(r).id)), ...drawn])].map((r) => ({ ...nameOf(r), x: r.v, pct: pctOf(r.s, rank, r.i) }))
    const auto = new Set([...hl, ...ranked.slice(0, 5).map((r) => rowInfo(r).id)])
    body = <>
      <Swarm svgRef={chartRef} width={width} height={narrow ? 320 : 260} pts={pts} stat={stat(rank)} highlight={auto} onPick={onPick} />
      {pts.length < ranked.length && <div className="lab-barsmore">{pts.length.toLocaleString()} of {ranked.length.toLocaleString()} drawn, spread evenly from first to last</div>}
    </>
  } else if (ct === 'dumbbell') {
    const from = E.seasons.includes(st.s1) ? st.s1 : E.seasons[E.seasons.indexOf(season) + 1] || season
    const d1 = files[from]
    const r1 = rankers[from]
    const rows = []
    if (d1 && r1) {
      const was = earlierValue(d1, r1.values(rank), st.all !== '1')
      for (const r of ranked) {
        const p = rowInfo(r)
        const a = was(p.id, p.pos)
        if (a == null) continue
        rows.push({ ...nameOf(r), a, b: r.v })
      }
      const lower = byKey.get(rank).lower
      rows.sort((a, b) => Math.abs(b.b - b.a) - Math.abs(a.b - a.a))
      if (st.dir === 'up') rows.sort((a, b) => (lower ? (a.b - a.a) - (b.b - b.a) : (b.b - b.a) - (a.b - a.a)))
      if (st.dir === 'down') rows.sort((a, b) => (lower ? (b.b - b.a) - (a.b - a.a) : (a.b - a.a) - (b.b - b.a)))
    }
    body = (
      <>
        <div className="lab-inline">
          <Field label="Compare with"><select value={from} onChange={(e) => set({ s1: e.target.value })}>{E.seasons.filter((s) => s < season).map((s) => <option key={s}>{s}</option>)}</select></Field>
          <div className="lab-seg sm" role="group" aria-label="Direction">
            {[['', 'Biggest moves'], ['up', 'Most improved'], ['down', 'Biggest drops']].map(([k, l]) => <button key={k} type="button" className={(st.dir || '') === k ? 'on' : ''} onClick={() => set({ dir: k || null })}>{l}</button>)}
          </div>
        </div>
        <Dumbbell svgRef={chartRef} width={width} rows={rows.slice(0, 20)} stat={stat(rank)} fromLabel={from} toLabel={season} onPick={onPick} />
      </>
    )
  } else if (ct === 'trend') {
    body = <TrendView {...{ home, posOnly, E, st, set, sport, entity, rank, byKey, stat, season, chartRef, ranked, rowInfo, width, narrow }} />
  } else if (ct === 'roll' && roll) {
    body = <RollView {...{ E, st, set, sport, season, files, ranked, rowInfo, chartRef, width, narrow, roll }} />
  }

  // search to highlight
  const found = q.length > 1 ? cohortRows.map((r) => rowInfo(r)).filter((p) => p.name.toLowerCase().includes(q.toLowerCase())).slice(0, 6) : []

  return (
    <div ref={boxRef} className="lab-chartwrap">
      {ct !== 'trend' && ct !== 'roll' && (
        <div className="lab-inline">
          <div className="lab-hlsearch">
            <span className="lab-searchin"><Icon n="search" /><input type="search" value={q} placeholder={`Highlight a ${E.noun}`} aria-label={`Highlight a ${E.noun}`} onChange={(e) => setQ(e.target.value)} /></span>
            {found.length > 0 && <div className="lab-found">{found.map((p) => <button key={p.id + p.season} type="button" onClick={() => { set({ hl: [...new Set([...(st.hl || []), p.id])] }); setQ('') }}><Face src={p.img} kind={E.faceKind} size={24} />{p.name} <small>{p.team}</small></button>)}</div>}
          </div>
          {(st.hl || []).length > 0 && <button type="button" className="lab-linkbtn" onClick={() => set({ hl: null })}>Clear highlights</button>}
          {ct === 'scatter' && <span className="lab-legend"><span><i className="dash" />Median of the group shown</span></span>}
          {(ct === 'bars' || ct === 'swarm') && <span className="lab-legend"><span className="lab-ramp"><em>Low percentile</em><i /><em>High</em></span>{ct === 'bars' && <span><i className="hatch" />Small sample</span>}</span>}
        </div>
      )}
      {body}
    </div>
  )
}

// Rolling windows over each player's games (src/lab/roll.js). Players are shared with the other
// charts through hl; the default is the top three of the stat the Lab is ranked on.
const ROLL_COLORS = ['#22395A', '#BC3A2C', '#C2A263', '#3A6B54', '#6B4E8C', '#1C4E86']
function RollView({ E, st, set, sport, season, files, ranked, rowInfo, chartRef, width, narrow, roll }) {
  const { stat, win, n, per, index, seasons, span } = roll
  const [data, setData] = useState({})
  const [err, setErr] = useState(null)
  const [q, setQ] = useState('')
  useEffect(() => {
    let live = true
    seasons.filter((s) => !data[s]).forEach((s) => loadRollSeason(sport, s).then((f) => {
      if (live) setData((d) => ({ ...d, [s]: { f, games: unpack(f), ix: new Map(f.id.map((id, i) => [id, i])) } }))
    }, (e) => { if (live) setErr(e.message) }))
    return () => { live = false }
  }, [seasons.join(), sport]) // eslint-disable-line react-hooks/exhaustive-deps
  const ready = seasons.length > 0 && seasons.every((s) => data[s])
  const cur = data[season]
  const byGames = st.rx === 'game'
  const longDate = span > 1
  const dfmt = (iso) => new Date(iso + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(longDate ? { year: 'numeric' } : {}), timeZone: 'UTC' })

  // the calendar: every date with a game in the loaded seasons, in order
  const cal = useMemo(() => {
    if (!ready) return null
    const dates = [...new Set(seasons.flatMap((s) => data[s].f.dates))].sort()
    const at = new Map(dates.map((d, i) => [d, i]))
    const ticks = [], breaks = []
    // a tick at the first game day of each half month (one season) or each month (more than
    // one), labelled with its real date
    let lastK = null
    dates.forEach((d, i) => {
      const k = seasons.length > 1 ? d.slice(0, 7) : d.slice(0, 7) + (+d.slice(8) >= 15 ? 'b' : 'a')
      if (k !== lastK) {
        const md = new Date(d + 'T12:00:00Z')
        ticks.push({ x: i, label: md.toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' }) + (seasons.length > 1 ? (md.getUTCMonth() === 0 ? ' ' + d.slice(2, 4) : '') : ' ' + md.getUTCDate()) })
        lastK = k
      }
    })
    seasons.slice(1).forEach((s) => { const d0 = data[s].f.dates[0]; if (at.has(d0)) breaks.push({ x: at.get(d0) - 0.5, label: s }) })
    return { at, ticks, breaks }
  }, [ready, seasons.join()]) // eslint-disable-line react-hooks/exhaustive-deps

  const gamesOf = (id) => seasons.flatMap((s) => { const h = data[s]; const i = h && h.ix.get(id); return i == null ? [] : h.games[i] })
  const defaults = useMemo(() => {
    if (!cur) return []
    const out = []
    for (const r of ranked) { const id = rowInfo(r).id; if (cur.ix.has(id) && !out.includes(id)) out.push(id); if (out.length === 3) break }
    return out
  }, [cur, ranked]) // eslint-disable-line react-hooks/exhaustive-deps
  const ids = (st.hl && st.hl.length ? st.hl : defaults).filter((id) => seasons.some((s) => data[s] && data[s].ix.has(id))).slice(0, 6)
  const focus = st.rf && ids.includes(st.rf) ? st.rf : null
  const labFile = files[season]
  const labIx = useMemo(() => (labFile ? new Map(labFile.id.map((id, i) => [String(id), i])) : new Map()), [labFile])
  const sfmt = ROLL_FMT[stat.unit] || ROLL_FMT.f1
  const statC = { label: stat.label + (stat.kind === 'count' ? (per === '36' ? ' per 36' : per === '100' ? ' per 100' : ' a game') : ''), fmt: sfmt, lower: stat.lower }

  const series = useMemo(() => {
    if (!ready) return []
    return ids.map((id, k) => {
      const games = gamesOf(id)
      const pts = rollWindows(games, stat, { by: win[0], n }, per)
      const hc = hotCold(pts, stat.lower)
      const pk = peaks(pts, stat.lower)
      const xOf = (p) => (byGames ? p.e + 1 : cal.at.get(games[p.e].date))
      const range = (p) => p.n === 1 ? dfmt(games[p.e].date) : `${dfmt(games[p.s].date)} to ${dfmt(games[p.e].date)}`
      const pt = (p) => ({
        x: xOf(p), v: p.v, low: p.low, hot: !!(hc.hot && !p.low && hc.hot(p.v)), cold: !!(hc.cold && !p.low && hc.cold(p.v)),
        tip: `${p.n} game${p.n === 1 ? '' : 's'}, ${range(p)}${win[0] === 'fga' ? ` · ${p.sums.fga} FGA` : win[0] === 'min' ? ` · ${Math.round(p.sums.min)} min` : ''}`,
      })
      const points = pts.map(pt)
      const h = data[season]
      const nm = h && h.ix.has(id) ? h.f.name[h.ix.get(id)] : seasons.map((s) => data[s].ix.has(id) && data[s].f.name[data[s].ix.get(id)]).filter(Boolean).pop()
      const li = labIx.get(String(id))
      const last = points[points.length - 1]
      return {
        id, name: nm || id, color: ROLL_COLORS[k % ROLL_COLORS.length], img: li != null ? faceOf(E, labFile, li) : null,
        team: games.length ? games[games.length - 1].team : '',
        pts: points, base: baseline(games, stat, per), games: games.length,
        best: pk.best ? { ...pt(pk.best), when: range(pk.best) } : null,
        worst: pk.worst ? { ...pt(pk.worst), when: range(pk.worst) } : null,
        now: last ? (last.hot ? 'hot' : last.cold ? 'cold' : 'mid') : null,
        hasBands: !!hc.hot,
      }
    })
  }, [ready, ids.join(), stat.key, win[0], n, per, byGames, cal, labIx]) // eslint-disable-line react-hooks/exhaustive-deps

  const league = useMemo(() => {
    if (!ready || byGames) return null
    const line = leagueLine(seasons.flatMap((s) => data[s].games), stat, per)
    return line ? line.map((p) => ({ ...p, x: cal.at.get(p.date) })) : null
  }, [ready, seasons.join(), stat.key, per, byGames, cal]) // eslint-disable-line react-hooks/exhaustive-deps

  const gameTicks = useMemo(() => {
    const maxG = Math.max(1, ...series.map((s) => s.games))
    const stepG = [5, 10, 20, 25, 50, 100].find((x) => maxG / x <= (narrow ? 5 : 9)) || 100
    const out = []; for (let g = stepG; g <= maxG; g += stepG) out.push({ x: g, label: 'G' + g })
    return out
  }, [series, narrow])

  const found = q.length > 1 && cur ? cur.f.name.map((nm, i) => [nm, i]).filter(([nm]) => norm(nm).includes(norm(q))).slice(0, 6) : []
  if (index && index.failed) return <p className="lab-error">Rolling charts could not load right now.</p>
  if (index && !index.seasons.includes(season)) {
    const s0 = index.seasons[0]
    return <p className="lab-empty">Rolling charts cover {index.seasons[index.seasons.length - 1]} to {s0}. {s0 && <button type="button" className="lab-linkbtn" onClick={() => set({ s: s0 })}>Show {s0}</button>}</p>
  }
  if (err) return <p className="lab-error">Could not load the games ({err}).</p>
  if (!ready || !cal) return <Loading kind="chart" label={`Loading every game of ${seasons.join(', ') || season}`} />

  const xTicks = byGames ? gameTicks : narrow ? cal.ticks.filter((_, j) => j % 2 === 0) : cal.ticks
  // a stat a season does not record: say so, never draw it as zero
  const need = (stat.needs || [])[0]
  const recorded = !need || seasons.some((s) => data[s].games.some((gs) => gs.some((g) => g[need] != null)))
  const trackThrough = seasons.map((s) => index && index.info && index.info[s] && index.info[s].tracking ? [s, index.info[s].tracking.through] : null).filter(Boolean)
  const off = seasons.map((s) => index && index.info && index.info[s] && index.info[s].shots && index.info[s].shots.off ? [s, index.info[s].shots.off, index.info[s].games] : null).filter(Boolean)
  return (
    <div>
      <div className="lab-inline">
        <div className="lab-hlsearch">
          <span className="lab-searchin"><Icon n="search" /><input type="search" value={q} placeholder={ids.length >= 6 ? 'Six players at most' : 'Add a player'} disabled={ids.length >= 6} aria-label="Add a player" onChange={(e) => setQ(e.target.value)} /></span>
          {found.length > 0 && <div className="lab-found">{found.map(([nm, i]) => { const id = cur.f.id[i]; const li = labIx.get(id); return <button key={id} type="button" onClick={() => { set({ hl: [...new Set([...ids, id])].slice(0, 6) }); setQ('') }}><Face src={li != null ? faceOf(E, labFile, li) : null} kind="person" size={24} />{nm} <small>{li != null ? labFile.team[li] : ''}</small></button> })}</div>}
        </div>
        <Field label="Seasons"><select value={span} onChange={(e) => set({ ry: e.target.value === '1' ? null : e.target.value })}>{[1, 2, 3].map((k) => <option key={k} value={k}>{k === 1 ? season + ' only' : `Last ${k}, windows run across`}</option>)}</select></Field>
        <div className="lab-seg sm" role="group" aria-label="Across">
          <button type="button" className={!byGames ? 'on' : ''} onClick={() => set({ rx: null })}>Calendar</button>
          <button type="button" className={byGames ? 'on' : ''} onClick={() => set({ rx: 'game' })}>His games</button>
        </div>
      </div>
      <p className="lab-legend">
        {league && <span><i className="dash grey" />League, season to date</span>}
        <span><i className="band" style={{ background: 'rgba(188,58,44,.18)' }} />Hot stretch</span>
        <span><i className="band" style={{ background: 'rgba(28,78,134,.18)' }} />Cold stretch</span>
        <span><i className="hollow" />Peak window</span>
        {stat.kind === 'rate' && <span><i className="dash" style={{ borderTopColor: 'var(--navy)' }} />Under {stat.minDen} attempts in the window</span>}
        <span className="lab-faint">{series.length > 1 ? 'Tap a line or a card to focus one player' : ''}</span>
      </p>
      {!recorded && <p className="lab-empty">{stat.label} is not recorded for {seasons.join(' or ')}. {need === 'sh' ? 'Shot-chart stats need the NBA shot chart for the season.' : need === 'as_m' ? 'Assisted makes are recorded from 2026-27 on.' : need === 'pfd' ? 'Fouls drawn are not in the season in progress (its box scores come from ESPN, which does not list them); finished seasons have them.' : stat.track ? 'NBA.com publishes its tracking and hustle numbers only as season totals, so WCE saves them game by game, starting in 2026-27.' : ''}</p>}
      {recorded && stat.track && trackThrough.length > 0 && <p className="lab-faint">NBA tracking, saved game by game: {trackThrough.map(([s0, t]) => `${s0} through ${t}`).join('; ')}. Games NBA.com did not track are skipped, so a window holds his last tracked games.</p>}
      {recorded && need === 'sh' && off.length > 0 && <p className="lab-faint">In {off.map(([s0, k, n0]) => `${s0} the shot chart and the box score disagree on ${k} of ${n0.toLocaleString()} player-games`).join('; ')}. Shot-chart stats follow the shot chart.</p>}
      {recorded && <RollChart svgRef={chartRef} width={width} height={narrow ? 380 : Math.round(Math.min(520, width * 0.5))} series={series} league={league}
        xTicks={xTicks} breaks={byGames ? [] : cal.breaks} stat={statC} focus={focus} xName={byGames ? 'His games' : 'Date'}
        onFocus={(id) => set({ rf: id })} />}
      {recorded && <div className="lab-rollcards">
        {series.map((s) => {
          const last = s.pts[s.pts.length - 1]
          return (
            <button key={s.id} type="button" className={'lab-rollcard' + (focus === s.id ? ' on' : '')} onClick={() => set({ rf: focus === s.id ? null : s.id })}>
              <Face src={s.img} kind="person" size={34} />
              <b><i style={{ background: s.color }} />{s.name}</b>
              <span>{s.now && s.hasBands ? <span className={'lab-now ' + s.now}>{s.now === 'hot' ? 'HOT NOW' : s.now === 'cold' ? 'COLD NOW' : 'STEADY'}</span> : <span className="lab-faint">{s.games} games</span>}
                <span role="button" tabIndex={0} className="lab-linkbtn" style={{ marginLeft: 8 }} onClick={(e) => { e.stopPropagation(); set({ hl: ids.filter((x) => x !== s.id), rf: focus === s.id ? null : st.rf }) }}>remove</span></span>
              {last ? (
                <dl>
                  <dt>Latest</dt><dd>{sfmt(last.v)}</dd>
                  <dt>Peak</dt><dd>{s.best ? `${sfmt(s.best.v)} · ${s.best.when}` : '—'}</dd>
                  <dt>Low</dt><dd>{s.worst ? `${sfmt(s.worst.v)} · ${s.worst.when}` : '—'}</dd>
                  <dt>His level</dt><dd>{sfmt(s.base)} over {s.games} games</dd>
                </dl>
              ) : <dl><dt>Windows</dt><dd>none full yet ({s.games} games)</dd></dl>}
            </button>
          )
        })}
      </div>}
    </div>
  )
}

function RollGuide({ stat, per, win, n, index }) {
  const how = {
    g: `his last ${n} games`,
    fga: `the fewest recent games that hold his last ${n} field-goal attempts`,
    min: `the fewest recent games that hold his last ${n} minutes`,
    days: `every game he played in the last ${n} days, counting the game day`,
  }[win[0]]
  const formula = stat.kind === 'rate' ? (stat.what || stat.label + ', worked out on the window\'s totals.') : per === '36' ? `${stat.label} over the window x 36 / his minutes over the window.` : per === '100' ? `${stat.label} over the window x 100 / his on-court possessions over the window (a box-score estimate).` : `${stat.label} over the window / games in the window.${stat.what ? ' ' + stat.what : ''}`
  return (
    <aside className="lab-guide">
      <h2>How rolling works</h2>
      <p>Each point ends at one game and looks back over {how}. A window always holds whole games, and only full windows are drawn. {formula} Hot and cold stretches are a player's own best and worst fifth of his windows in what is shown (10 or more windows needed), so they say when he was at his best, not how he compares with others.{stat.kind === 'rate' ? ` A dashed line marks a window with fewer than ${stat.minDen} attempts.` : ''}</p>
      <p className="lab-faint">Source: {stat && stat.track ? 'NBA.com player tracking and hustle, saved one game day at a time by WCE and checked against NBA.com\'s own season totals, 2026-27 on (Data Room nba.tracking_games)' : `NBA.com box scores through the WCE Data Room${index && index.seasons && index.seasons.length ? `, ${index.seasons[index.seasons.length - 1]} to ${index.seasons[0]}` : ''}`}, regular season.</p>
    </aside>
  )
}

function TrendView({ home, posOnly, E, st, set, sport, entity, rank, byKey, stat, season, chartRef, ranked, rowInfo, width, narrow }) {
  const [data, setData] = useState({})
  const svTop = useMemo(() => { // default: the three most valuable this season, not three small samples
    const d = data[season]; if (!d) return null
    const k = byKey.has('sv') ? 'sv' : rank, col = d.r.values(k)
    return col && bestThree(d.d, col, byKey.get(k).lower, posOnly)
  }, [data, season, posOnly]) // eslint-disable-line react-hooks/exhaustive-deps
  const ids = (st.hl && st.hl.length ? st.hl : svTop || ranked.slice(0, 3).map((r) => rowInfo(r).id)).slice(0, 6)
  const span = Math.min(E.seasons.length, toNum(st.yrs) || 10)
  const i0 = E.seasons.indexOf(season)
  const seasons = E.seasons.slice(i0, i0 + span).reverse()
  const [q, setQ] = useState('')
  useEffect(() => {
    let live = true
    const more = moreFor(E, [rank])
    Promise.all(seasons.map((s) => loadSeason(sport, entity, s, more).then((d) => [s, d]).catch(() => [s, null]))).then((arr) => {
      if (!live) return
      const o = {}
      for (const [s, d] of arr) if (d) o[s] = { d, r: makeRankerCache(d, E.stats) }
      setData(o)
    })
    return () => { live = false }
  }, [seasons.join(), sport, entity, moreFor(E, [rank])]) // eslint-disable-line react-hooks/exhaustive-deps
  const custom = byKey.get(rank).custom
  const names = {}
  const series = ids.map((id) => ({
    id,
    name: '',
    points: seasons.map((s) => {
      const h = data[s]; if (!h) return { season: s, v: null }
      const col = custom ? null : h.r.values(rank)
      const i = rowWith(h.d, col, id, posOnly); if (i == null) return { season: s, v: null }
      names[id] = h.d.name[i]
      return { season: s, v: col ? col[i] : null, pct: custom ? null : h.r.pct(rank, i, home), low: (h.d.lo[rank] || []).includes(i) }
    }),
  })).map((s) => ({ ...s, name: names[s.id] || s.id }))
  // league median line, qualified players
  const med = { id: '_med', name: posOnly ? 'Median' : 'League median', dash: true, color: '#8B9099', points: seasons.map((s) => { const h = data[s]; if (!h || custom) return { season: s, v: null }; const col = h.r.values(rank); if (!col) return { season: s, v: null }; const a = []; col.forEach((v, i) => { if (h.d.q[i] && !miss(v) && (!posOnly || h.d.pos[i] === posOnly)) a.push(v) }); a.sort((x, y) => x - y); return { season: s, v: a.length ? a[Math.floor(a.length / 2)] : null } }) }
  const found = q.length > 1 && data[season] ? data[season].d.name.map((n, i) => [n, i]).filter(([n]) => n.toLowerCase().includes(q.toLowerCase())).slice(0, 6) : []
  if (custom) return <p className="lab-empty">Careers work on published stats. Pick one in the sentence above.</p>
  return (
    <div>
      <div className="lab-inline">
        <Field label="Seasons"><select value={span} onChange={(e) => set({ yrs: e.target.value })}>{[5, 10, 15, 20, 30].map((n) => <option key={n} value={n}>Last {n}</option>)}</select></Field>
        <div className="lab-hlsearch">
          <span className="lab-searchin"><Icon n="search" /><input type="search" value={q} placeholder={`Add a ${E.noun} from ${season}`} aria-label={`Add a ${E.noun}`} onChange={(e) => setQ(e.target.value)} /></span>
          {found.length > 0 && <div className="lab-found">{found.map(([n, i]) => <button key={i} type="button" onClick={() => { set({ hl: [...new Set([...ids, data[season].d.id[i]])].slice(0, 6) }); setQ('') }}><Face src={faceOf(E, data[season].d, i)} kind={E.faceKind} size={24} />{n} <small>{data[season].d.team[i]}</small></button>)}</div>}
        </div>
        <span className="lab-tags">{ids.map((id) => <span key={id} className="lab-tag">{names[id] || id}<button type="button" aria-label="Remove" onClick={() => set({ hl: ids.filter((x) => x !== id) })}><Icon n="x" /></button></span>)}</span>
      </div>
      <p className="lab-legend"><span><i className="dash grey" />{posOnly ? 'Median, qualified ' + (E.posNoun[posOnly] || posOnly) : `League median, qualified ${plural(E.noun)}`}</span><span><i className="hollow" />Small sample</span></p>
      <Trend svgRef={chartRef} width={width} height={narrow ? 380 : Math.round(width * 0.48)} series={[med, ...series]} seasons={seasons} stat={stat(rank)} />
    </div>
  )
}

// ---- stat picker -------------------------------------------------------------------------

// A pop-up over the whole window: drawn at the top of the page (not inside the Lab, whose page
// wrapper is animated and would pin it to the page instead of the screen), centred on screen,
// with the page behind it held still while it is open.
function Modal({ label, onClose, children }) {
  useEffect(() => {
    const b = document.body.style, prev = b.overflow
    b.overflow = 'hidden'
    return () => { b.overflow = prev }
  }, [])
  return createPortal(
    <div className="lab lab-modal" role="dialog" aria-modal="true" aria-label={label} onClick={(e) => e.target === e.currentTarget && onClose()}>
      {children}
    </div>,
    document.body,
  )
}

function StatPicker({ stats, E, season, title, current, onClose, onPick }) {
  const [q, setQ] = useState('')
  const [grp, setGrp] = useState('')
  const ref = useRef(null)
  useEffect(() => { if (ref.current && window.innerWidth > 640) ref.current.focus(); const k = (e) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [onClose])
  const gname = (s) => (s.group === 'mine' ? 'Your stats' : E.groups[s.group] || s.group)
  const allGroups = [...new Set(stats.map(gname))]
  const groups = {}
  const words = q.toLowerCase().split(/\s+/).filter(Boolean)
  for (const s of stats) {
    const hay = (s.label + ' ' + s.key + ' ' + (s.sub || '') + ' ' + (s.what || '')).toLowerCase()
    if (words.length && !words.every((w) => hay.includes(w))) continue
    if (grp && gname(s) !== grp) continue
    const g = gname(s) + (s.sub && s.group !== 'mine' ? ' · ' + s.sub : '')
    ;(groups[g] || (groups[g] = [])).push(s)
  }
  return (
    <Modal label={title} onClose={onClose}>
      <div className="lab-sheet">
        <div className="lab-grab" aria-hidden="true" />
        <div className="lab-sheet-h"><h2>{title}</h2><button type="button" className="lab-x" onClick={onClose} aria-label="Close"><Icon n="x" /></button></div>
        <span className="lab-searchin big"><Icon n="search" /><input ref={ref} type="search" placeholder={`Search ${stats.length} stats: "three", "rim", "turnover"…`} value={q} onChange={(e) => setQ(e.target.value)} /></span>
        {allGroups.length > 1 && (
          <div className="lab-gchips">
            <button type="button" className={grp ? '' : 'on'} onClick={() => setGrp('')}>All</button>
            {allGroups.map((g) => <button key={g} type="button" className={grp === g ? 'on' : ''} onClick={() => setGrp(g)}>{g}</button>)}
          </div>
        )}
        <div className="lab-statlist">
          {Object.entries(groups).map(([g, list]) => (
            <div key={g} className="lab-sgroup">
              <h3>{g}</h3>
              {list.map((s) => {
                const off = !s.custom && !trackedIn(s, season)
                return (
                  <button key={s.key} type="button" className={'lab-sopt' + (s.key === current ? ' on' : '')} onClick={() => onPick(s.key)}>
                    <span>
                      <b>{s.label}{s.ctx && <em className="lab-ctx">context</em>}{off && <em className="lab-off">from {s.since}</em>}</b>
                      <small>{s.what}</small>
                    </span>
                    {s.key === current && <i className="lab-ck" aria-label="Current">✓</i>}
                  </button>
                )
              })}
            </div>
          ))}
          {!Object.keys(groups).length && <p className="lab-empty">No stat matches “{q}”.</p>}
        </div>
      </div>
    </Modal>
  )
}

// ---- make your own stat ------------------------------------------------------------------

function CustomBuilder({ init, stats, posOnly, onClose, onSave }) {
  const [kind, setKind] = useState(init.kind || 'blend')
  const [name, setName] = useState(init.name || '')
  const [pool, setPool] = useState(posOnly ? 'pos' : init.pool || 'league')
  const [parts, setParts] = useState(init.parts || blendDefaults(stats))
  const [expr, setExpr] = useState(init.expr || '')
  const [q, setQ] = useState('')
  const byKey = new Map(stats.map((s) => [s.key, s]))
  const menu = blendable(stats) // a link made before may hold a context stat: it is shown, not swapped for another name
  let error = null
  if (kind === 'formula' && expr) { try { parseFormula(expr, (k) => byKey.has(k)) } catch (e) { error = e.message } }
  const can = name.trim() && (kind === 'blend' ? parts.length > 0 : expr && !error)
  const matches = q.length > 1 ? stats.filter((s) => (s.label + ' ' + s.key).toLowerCase().includes(q.toLowerCase())).slice(0, 8) : []
  return (
    <Modal label="Make your own stat" onClose={onClose}>
      <div className="lab-sheet">
        <div className="lab-grab" aria-hidden="true" />
        <div className="lab-sheet-h"><h2>Invent your own stat</h2><button type="button" className="lab-x" onClick={onClose} aria-label="Close"><Icon n="x" /></button></div>
        <p className="lab-faint">Your stat lives in the link, so anyone you send it to sees the same thing. It is always labelled as yours, not ours.</p>
        <Field label="Name"><input value={name} maxLength={40} placeholder="Two-way wing score" onChange={(e) => setName(e.target.value)} /></Field>
        <div className="lab-seg sm" role="group" aria-label="Kind">
          <button type="button" className={kind === 'blend' ? 'on' : ''} onClick={() => setKind('blend')}>Blend percentiles</button>
          <button type="button" className={kind === 'formula' ? 'on' : ''} onClick={() => setKind('formula')}>Write a formula</button>
        </div>
        {kind === 'blend' ? (
          <>
            <p className="lab-faint">A 0 to 100 score: the weighted average of each stat's percentile. Lower-is-better stats are already flipped. A row missing any part is left blank.</p>
            {parts.map((p, i) => (
              <div key={i} className="lab-part">
                <select value={p.key} onChange={(e) => setParts(parts.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))}>
                  {(menu.some((s) => s.key === p.key) || !byKey.has(p.key) ? menu : [byKey.get(p.key), ...menu]).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                </select>
                <input type="range" min="1" max="5" value={p.w} onChange={(e) => setParts(parts.map((x, j) => (j === i ? { ...x, w: +e.target.value } : x)))} aria-label="Weight" />
                <span className="lab-w">×{p.w}</span>
                <button type="button" className="lab-x" aria-label="Remove" onClick={() => setParts(parts.filter((_, j) => j !== i))}><Icon n="x" /></button>
              </div>
            ))}
            {parts.length < 8 && <button type="button" className="lab-linkbtn" onClick={() => setParts([...parts, { key: menu[0].key, w: 1 }])}>+ Add a stat</button>}
            {!posOnly && <div className="lab-inline">
              <span className="lab-faint">Percentiles vs</span>
              <div className="lab-seg sm" role="group">
                <button type="button" className={pool === 'league' ? 'on' : ''} onClick={() => setPool('league')}>League</button>
                <button type="button" className={pool === 'pos' ? 'on' : ''} onClick={() => setPool('pos')}>Own position</button>
              </div>
            </div>}
          </>
        ) : (
          <>
            <p className="lab-faint">Arithmetic on the values: + − × ÷ and brackets, with stat keys. Example: <code>pts / tov</code> or <code>(ast + stl) * 2</code>.</p>
            <input className="lab-input" value={expr} placeholder="ast / tov" onChange={(e) => setExpr(e.target.value)} aria-label="Formula" />
            {error && <p className="lab-error">{error}</p>}
            <Field label="Look up a key"><input type="search" value={q} placeholder="Search stats" onChange={(e) => setQ(e.target.value)} /></Field>
            <div className="lab-keys">{matches.map((s) => <button key={s.key} type="button" onClick={() => { setExpr((expr ? expr + ' ' : '') + s.key); setQ('') }}><code>{s.key}</code> {s.label}</button>)}</div>
          </>
        )}
        <div className="lab-sheet-f">
          <button type="button" className="lab-btn" onClick={onClose}>Cancel</button>
          <button type="button" className="lab-btn navy" disabled={!can} onClick={() => onSave({ name: name.trim(), kind, pool, parts, expr })}>Save and rank by it</button>
        </div>
      </div>
    </Modal>
  )
}

function StatGuide({ stat, season, E }) {
  if (!stat) return null
  if (stat.custom) return null
  return (
    <aside className="lab-guide">
      <h2>{stat.label}</h2>
      {stat.what && <p>{stat.what}</p>}
      <dl>
        {stat.formula && <><dt>Formula</dt><dd>{stat.formula}</dd></>}
        {stat.use && <><dt>Use it for</dt><dd>{stat.use}</dd></>}
        {stat.not && <><dt>What it can’t say</dt><dd>{stat.not}</dd></>}
        {stat.source && <><dt>Source</dt><dd>{stat.source}</dd></>}
        {stat.sample && <><dt>Sample</dt><dd>{stat.sample}</dd></>}
        <dt>Tracked</dt><dd>From {stat.since}{!trackedIn(stat, season) ? `, so not in ${season}` : ''}.{stat.lower ? ' Lower is better, so its percentile is flipped.' : ''}{stat.ctx ? ' A context stat: how much, not good or bad, so its bar is grey.' : ''}</dd>
      </dl>
      <a className="lab-linkbtn" href={E.link ? E.link.split(/[?#]/)[0] : '#'}>Open the {E.noun} cards</a>
    </aside>
  )
}

function useWidth() {
  const ref = useRef(null)
  const [w, setW] = useState(0)
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver((es) => setW(Math.round(es[0].contentRect.width)))
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [])
  return [ref, w]
}

function EditTitle({ value, onChange }) {
  const [edit, setEdit] = useState(false)
  if (edit) return <input className="lab-title" autoFocus value={value} aria-label="Title" onChange={(e) => onChange(e.target.value)} onBlur={() => setEdit(false)} onKeyDown={(e) => e.key === 'Enter' && setEdit(false)} />
  return (
    <h2 className="lab-titleh"><button type="button" className="lab-titlebtn" onClick={() => setEdit(true)} title="Rename this view">{value}</button></h2>
  )
}
