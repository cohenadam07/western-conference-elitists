// WCE Lab: the Leaderboard and Chart Builder for every Savant (/lab).
//
// Everything a reader builds is in the address bar, so every view is a link. Values come from
// lab-data/ (scripts/lib/lab-data.mjs); ranking and custom stats are in src/lab/engine.js.

import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import '../lab/lab.css'
import usePageMeta from '../lib/usePageMeta.js'
import {
  SPORT_NAMES, SPORT_ORDER, colorAt, decodeState, encodeState, filterRows, fmt, loadIndex, loadMeta,
  loadSeason, makeRanker, miss, ordinal, parseFormula, toCSV, trackedIn, lowSet,
} from '../lab/engine.js'
import { Bars, Defs, Dumbbell, POS_COLORS, Scatter, Spark, Swarm, Trend } from '../lab/charts.jsx'
import { renderShare } from '../lab/share.js'
import { ZoomScatter } from '../lab/zoom.jsx'

const MAX_COLS = 10
// a season in progress with estimates to settle small samples on (coaches and teams have none)
const canSettle = (f) => !!(f && f.in_progress && f.est && Object.keys(f.est).length)
const plural = (n) => (/(ch|sh|s|x)$/.test(n) ? n + 'es' : n + 's')
const CHARTS = [
  ['scatter', 'Scatter', 'Any stat against any stat'],
  ['bars', 'Ranked bars', 'The top of one stat'],
  ['swarm', 'Distribution', 'Where everyone sits'],
  ['dumbbell', 'Then vs now', 'Who moved most since a past season'],
  ['trend', 'Over time', '{Nouns} across their seasons'],
]
const BASES = [['league', 'League'], ['pos', 'Position'], ['cohort', 'Your filters']]

const toNum = (v) => (v == null || v === '' ? null : Number.isFinite(+v) ? +v : null)
const short = (n) => { const p = String(n).split(' '); return p.length > 1 ? p[0][0] + '. ' + p.slice(1).join(' ') : n }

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

  return (
    <div className="lab">
      <header className="lab-hero">
        <div className="lab-wrap">
          <p className="lab-kicker">WCE Lab</p>
          <h1 className="lab-h1">Build any leaderboard. <em>Chart any stat.</em></h1>
          <p className="lab-dek">Every stat on every Savant, ranked against the pool you choose, in a table or a chart you can share. Free.</p>
          <nav className="lab-sports" aria-label="Sport">
            {sports.map((s) => (
              <button key={s.sport} type="button" disabled={s.soon} aria-pressed={s.sport === sport}
                className={'lab-sport' + (s.sport === sport ? ' on' : '')}
                onClick={() => set({ sport: s.sport, e: null, s: null, s0: null, r: null, c: null, x: null, y: null, hl: null, cx: null, pos: null, tm: null }, true)}>
                {SPORT_NAMES[s.sport]}{s.soon && <span className="lab-soon">soon</span>}
              </button>
            ))}
          </nav>
        </div>
      </header>
      {err && <div className="lab-wrap"><p className="lab-error">The Lab could not load its data ({err}). Try again in a minute.</p></div>}
      {!err && !E && <div className="lab-wrap"><p className="lab-loading">Loading…</p></div>}
      {E && <Builder key={sport + entity} sport={sport} meta={meta} entity={entity} E={E} st={st} set={set} entityKeys={entityKeys} />}
    </div>
  )
}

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
  const posLegend = !posReq && E.positions && E.positions.every((p) => POS_COLORS[p])
  const win = E.windows && E.windows.includes(st.w) && season === E.seasons[0] && !multi ? st.w : 'season'
  const customs = useMemo(() => (Array.isArray(st.cx) ? st.cx : []).map((c, i) => ({ ...c, key: 'my' + (i + 1) })), [st.cx])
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
  const topN = toNum(st.n) || 25
  const filters = {
    qualOnly: st.all !== '1',
    pos: curPos,
    team: st.tm || '',
    conf: st.cf || '',
    ageMin: toNum(st.amin), ageMax: toNum(st.amax), expMin: toNum(st.xmin), expMax: toNum(st.xmax),
    minKey: E.minStat ? E.minStat.key : null,
    minVal: toNum(st.mpg) || 0,
    search: st.q || '',
  }

  // ---- data ----
  const [files, setFiles] = useState({})
  const [loadErr, setLoadErr] = useState(null)
  const need = useMemo(() => {
    const out = new Set(seasonsIn)
    if (mode === 'chart' && st.ct === 'dumbbell') out.add(E.seasons.includes(st.s1) ? st.s1 : E.seasons[E.seasons.indexOf(season) + 1] || season)
    return [...out]
  }, [seasonsIn.join(), mode, st.ct, st.s1]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let live = true
    need.filter((s) => !files[s]).forEach((s) => loadSeason(sport, entity, s)
      .then((d) => { if (live) setFiles((f) => ({ ...f, [s]: d })) })
      .catch((e) => { if (live) setLoadErr(e.message) }))
    return () => { live = false }
  }, [need.join()]) // eslint-disable-line react-hooks/exhaustive-deps
  const ready = need.every((s) => files[s])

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
      for (const i of cohortBySeason[s]) if (!miss(col[i])) out.push({ s, i, v: col[i] })
    }
    out.sort((a, b) => (lower ? a.v - b.v : b.v - a.v))
    return out
  }, [ready, rankers, cohortBySeason, rank]) // eslint-disable-line react-hooks/exhaustive-deps

  const teams = useMemo(() => {
    const d = files[season]
    return d ? [...new Set(d.team.filter(Boolean))].sort() : []
  }, [files, season])
  const confs = useMemo(() => {
    const d = files[season]
    return d && d.conf ? [...new Set(d.conf.filter(Boolean))].sort() : []
  }, [files, season])

  const poolLine = (() => {
    const posWord = filters.pos !== 'All' ? (E.posNoun[filters.pos] || filters.pos) : null
    const when = multi ? `${multi} to ${season}, each season against its own` : sLab(season)
    const whenW = E.poolWhen === false && !multi ? '' : `, ${when}`
    const b = basis === 'league' ? `${E.pool}` : basis === 'pos' ? (posReq ? `qualified ${E.posNoun[curPos] || curPos}` : `qualified ${plural(E.noun)} in the same ${(E.posWord || 'position').toLowerCase()}`) : `the ${ranked.length.toLocaleString()} ${plural(E.noun)} that match your filters`
    const winW = win !== 'season' ? `, ${E.windowLabels[win]}` : ''
    const settleW = canSettle(files[season]) && settled && win === 'season' ? '. Season in progress: small samples ranked where they are likely to settle (◆)' : ''
    return `Percentiles vs ${b}${whenW}${winW}${posWord && basis !== 'cohort' && !posReq ? `. Showing ${posWord}` : ''}${settleW}.`
  })()

  const [picker, setPicker] = useState(null) // 'rank' | 'col' | 'x' | 'y'
  const [builder, setBuilder] = useState(null)
  const [more, setMore] = useState(!!(st.amin || st.amax || st.xmin || st.xmax || st.mpg || st.tm))
  const [shareMsg, setShareMsg] = useState('')
  const chartRef = useRef(null)

  const throughW = files[season] && files[season].through ? `Data through ${files[season].through}.` : ''

  const pick = (row) => { if (E.link) window.location.href = E.link.replace('{id}', encodeURIComponent(row.id)).replace('{season}', encodeURIComponent(row.season || season)) }

  const copyLink = () => {
    if (navigator.clipboard) navigator.clipboard.writeText(window.location.href).then(() => { setShareMsg('Link copied'); setTimeout(() => setShareMsg(''), 1600) }, () => {})
  }

  const rowInfo = (r) => {
    const d = files[r.s]
    // bubble size in the full-screen scatter: minutes where the file has them, else games
    const size = d.min && !miss(d.min[r.i]) ? d.min[r.i] : d.gp && !miss(d.gp[r.i]) && !(d.min && d.min.some((x) => !miss(x))) ? d.gp[r.i] : null
    return { id: d.id[r.i], name: d.name[r.i], team: d.team[r.i], pos: d.pos[r.i], q: d.q[r.i], season: r.s, size, img: d.img ? d.img[r.i] : null }
  }

  const csv = () => {
    const ks = [rank, ...cols]
    const head = ['Rank', 'Name', 'Team', 'Position', 'Season', ...ks.flatMap((k) => [byKey.get(k).label, byKey.get(k).label + ' percentile'])]
    const body = ranked.map((r, n) => { const p = rowInfo(r); return [n + 1, p.name, p.team, p.pos, r.s, ...ks.flatMap((k) => { const v = valOf(r.s, k, r.i); return [miss(v) ? '' : fmtOf(k)(v), pctOf(r.s, k, r.i) ?? ''] })] })
    const blob = new Blob([toCSV(head, body)], { type: 'text/csv' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `wce-lab-${sport}-${byKey.get(rank).label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${season}.csv`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  }

  const title = st.t || (mode === 'lb' ? `${byKey.get(rank).label} leaders` : chartTitle())
  function chartTitle() {
    const ct = st.ct || 'scatter'
    const x = byKey.get(st.x) || byKey.get((E.charts[0] || [])[0]) || byKey.get(rank)
    const y = byKey.get(st.y) || byKey.get((E.charts[0] || [])[1]) || byKey.get(rank)
    if (ct === 'scatter') { const hit = E.charts.find((c) => c[0] === x.key && c[1] === y.key); return hit ? hit[2] : `${y.label} against ${x.label}` }
    if (ct === 'bars') return `Who leads in ${byKey.get(rank).label.toLowerCase()}?`
    if (ct === 'swarm') return `Where everyone sits in ${byKey.get(rank).label.toLowerCase()}`
    if (ct === 'dumbbell') return `Who moved most in ${byKey.get(rank).label.toLowerCase()}?`
    return `${byKey.get(rank).label} over time`
  }

  const share = async (size) => {
    setShareMsg('Making image…')
    try {
      const sub = poolLine.replace(/\.$/, '')
      let body
      if (mode === 'chart') body = { kind: 'svg', svg: chartRef.current, legend: (st.ct || 'scatter') === 'scatter' && posLegend ? Object.entries(POS_COLORS) : null }
      else body = { kind: 'table', head: ['#', (E.noun[0].toUpperCase() + E.noun.slice(1)), ...[rank, ...cols].map((k) => byKey.get(k).label)], rows: ranked.slice(0, Math.min(topN, size === 'x' ? 12 : 18)).map((r, n) => { const p = rowInfo(r); return [String(n + 1), p.name + (multi ? ' ' + r.s.slice(2) : ''), ...[rank, ...cols].map((k) => { const v = valOf(r.s, k, r.i); const pc = pctOf(r.s, k, r.i); return { t: display === 'pct' ? (pc == null ? '—' : String(pc)) : fmtOf(k)(v, pc), p: byKey.get(k).ctx ? null : pc } })] }) }
      const blob = await renderShare({ size, title, sub, body, foot: `wcehoops.com/lab · ${meta.product} · ${throughW || season}` })
      const name = `wce-lab-${sport}-${size}.png`
      const file = new File([blob], name, { type: 'image/png' })
      if (navigator.canShare && navigator.canShare({ files: [file] })) { try { await navigator.share({ files: [file], title }); setShareMsg(''); return } catch (e) { if (e && e.name === 'AbortError') { setShareMsg(''); return } } }
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000)
      setShareMsg('Image saved')
    } catch (e) {
      console.error(e)
      setShareMsg('Could not make the image')
    }
    setTimeout(() => setShareMsg(''), 2000)
  }

  return (
    <div className="lab-wrap lab-body">
      <div className="lab-bar">
        <div className="lab-seg" role="group" aria-label="Mode">
          <button type="button" className={mode === 'lb' ? 'on' : ''} onClick={() => set({ m: null }, true)}>Leaderboard</button>
          <button type="button" className={mode === 'chart' ? 'on' : ''} onClick={() => set({ m: 'chart' }, true)}>Chart</button>
        </div>
        {entityKeys.length > 1 && (
          <div className="lab-seg" role="group" aria-label="Who">
            {entityKeys.map((k) => <button key={k} type="button" className={k === entity ? 'on' : ''} onClick={() => set({ e: k, r: null, c: null, pos: null }, true)}>{meta.entities[k].label}</button>)}
          </div>
        )}
        <div className="lab-actions">
          <button type="button" className="lab-act" onClick={copyLink}>Copy link</button>
          <ShareMenu onPick={share} />
          {mode === 'lb' && <button type="button" className="lab-act" onClick={csv}>CSV</button>}
          {shareMsg && <span className="lab-msg" role="status">{shareMsg}</span>}
        </div>
      </div>

      <div className="lab-presets">
        <span className="lab-lab">Start from</span>
        {(mode === 'lb' ? E.presets : E.charts.map((c) => ({ name: c[2], x: c[0], y: c[1] }))).map((p) => (
          <button key={p.name} type="button" className="lab-chip" onClick={() => {
            if (mode === 'lb') set({ r: p.rank, c: p.cols, pos: p.pos || null, amax: p.ageMax || null, mpg: p.min || null, t: null })
            else set({ ct: 'scatter', x: p.x, y: p.y, t: null })
          }}>{p.name}</button>
        ))}
      </div>

      <section className="lab-controls" aria-label="Filters">
        <Field label={E.seasonWord || 'Season'}>
          <select value={season} onChange={(e) => set({ s: e.target.value, s0: multi && multi < e.target.value ? multi : null, tm: null })}>
            {E.seasons.map((s) => <option key={s} value={s}>{sLab(s)}{E.info[s] && E.info[s].in_progress ? ' (in progress)' : ''}</option>)}
          </select>
        </Field>
        {!E.noRange && <Field label="Back to">
          <select value={multi || ''} onChange={(e) => set({ s0: e.target.value || null, w: null })}>
            <option value="">This season only</option>
            {E.seasons.filter((s) => s < season).slice(0, 29).map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </Field>}
        {!(mode === 'chart' && (st.ct || 'scatter') === 'scatter') && (
          <Field label={mode === 'chart' ? 'Stat' : 'Rank by'}>
            <button type="button" className="lab-statbtn" onClick={() => setPicker('rank')}>{byKey.get(rank).label}<span aria-hidden="true">▾</span></button>
          </Field>
        )}
        {E.positions && (
          <Field label={E.posWord || 'Position'}>
            <select value={filters.pos} onChange={(e) => set({ pos: e.target.value === 'All' ? null : e.target.value, ...(posReq ? { r: null, c: null, x: null, y: null, hl: null } : {}) })}>
              {!posReq && <option>All</option>}{E.positions.map((p) => <option key={p} value={p}>{E.posLabels ? E.posLabels[p] : p}</option>)}
            </select>
          </Field>
        )}
        {mode === 'lb' && (
          <Field label="Show">
            <select value={topN} onChange={(e) => set({ n: e.target.value === '25' ? null : e.target.value })}>
              {[10, 25, 50, 100, 250].map((n) => <option key={n} value={n}>Top {n}</option>)}
            </select>
          </Field>
        )}
        <Field label="Find">
          <input type="search" placeholder="Name or team" value={filters.search} onChange={(e) => set({ q: e.target.value || null })} />
        </Field>
        <button type="button" className="lab-more" onClick={() => setMore(!more)} aria-expanded={more}>{more ? '− Fewer filters' : '+ More filters'}</button>
        {more && (
          <div className="lab-adv">
            {E.filters.includes('team') && (
              <Field label="Team"><select value={filters.team} onChange={(e) => set({ tm: e.target.value || null })}><option value="">All teams</option>{teams.map((t) => <option key={t}>{t}</option>)}</select></Field>
            )}
            {E.filters.includes('conf') && confs.length > 0 && (
              <Field label={E.confLabel || 'Conference'}><select value={filters.conf} onChange={(e) => set({ cf: e.target.value || null })}><option value="">All</option>{confs.map((t) => <option key={t}>{t}</option>)}</select></Field>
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
            <label className="lab-check"><input type="checkbox" checked={!filters.qualOnly} onChange={(e) => set({ all: e.target.checked ? '1' : null })} /> Include {E.label.toLowerCase()} under the qualifying bar</label>
          </div>
        )}
      </section>

      <div className="lab-toggles">
        <span className="lab-lab">Percentiles vs</span>
        <div className="lab-seg sm" role="group" aria-label="Percentile pool">
          {bases.map(([k, l]) => <button key={k} type="button" className={basis === k ? 'on' : ''} onClick={() => set({ b: k === home ? null : k })}>{l}</button>)}
        </div>
        {mode === 'lb' && <>
          <span className="lab-lab">Show</span>
          <div className="lab-seg sm" role="group" aria-label="Display">
            <button type="button" className={display === 'value' ? 'on' : ''} onClick={() => set({ d: null })}>Values</button>
            <button type="button" className={display === 'pct' ? 'on' : ''} onClick={() => set({ d: 'pct' })}>Percentiles</button>
          </div>
        </>}
        {canSettle(files[season]) && win === 'season' && (
          <>
            <span className="lab-lab">Small samples</span>
            <div className="lab-seg sm" role="group" aria-label="Settled or raw">
              <button type="button" className={settled ? 'on' : ''} onClick={() => set({ raw: null })}>Settled</button>
              <button type="button" className={!settled ? 'on' : ''} onClick={() => set({ raw: '1' })}>Raw</button>
            </div>
          </>
        )}
        <button type="button" className="lab-mine" onClick={() => setBuilder({})}>+ Make your own stat</button>
      </div>

      {customs.length > 0 && (
        <div className="lab-customs">
          {customs.map((c, i) => (
            <span key={c.key} className="lab-custom">
              <button type="button" className="lab-linkbtn" onClick={() => set({ r: c.key })}><b>{c.name}</b></button>
              <span className="lab-faint">{c.kind === 'blend' ? c.parts.map((p) => `${p.w}× ${(byKey.get(p.key) || {}).label}`).join(' + ') : c.expr}</span>
              <button type="button" className="lab-x" aria-label={'Edit ' + c.name} onClick={() => setBuilder({ ...c, idx: i })}>edit</button>
              <button type="button" className="lab-x" aria-label={'Remove ' + c.name} onClick={() => { const cx = st.cx.filter((_, j) => j !== i); set({ cx, r: rank === c.key ? null : rank, c: cols.filter((k) => k !== c.key) }) }}>×</button>
            </span>
          ))}
        </div>
      )}

      <div className="lab-panel">
        <div className="lab-panel-h">
          <EditTitle value={title} onChange={(v) => set({ t: v || null })} />
          <p className="lab-pool">{poolLine} {throughW}</p>
        </div>
        {loadErr && <p className="lab-error">Could not load a season ({loadErr}).</p>}
        {!ready && !loadErr && <p className="lab-loading">Loading {need.join(', ')}…</p>}
        {ready && mode === 'lb' && (
          <Table {...{ home, E, files, ranked, rank, cols, byKey, topN, display, pctOf, valOf, fmtOf, rowInfo, multi, season, sport, entity, win, basis, cohortBySeason }}
            onSort={(k) => set({ r: k, c: [rank, ...cols.filter((x) => x !== k)].slice(0, MAX_COLS) })}
            onRemove={(k) => set({ c: cols.filter((x) => x !== k) })}
            onAdd={() => setPicker('col')} onPick={pick} />
        )}
        {ready && mode === 'chart' && (
          <ChartView {...{ home, posOnly: posReq ? curPos : null, E, st, set, files, ranked, rank, byKey, pctOf, valOf, fmtOf, rowInfo, season, multi, sport, entity, setPicker, chartRef, basis, cohortBySeason, rankers, title, poolLine }} onPick={pick} />
        )}
      </div>

      {(mode === 'chart' && (st.ct || 'scatter') === 'scatter'
        ? [byKey.has(st.x) ? st.x : (E.charts[0] || [])[0], byKey.has(st.y) ? st.y : (E.charts[0] || [])[1]]
        : [rank]).filter((k, j, a) => k && a.indexOf(k) === j).map((k) => <StatGuide key={k} stat={byKey.get(k)} season={season} E={E} />)}
      <p className="lab-foot">{E.product || meta.product} data. {E.qualify} Source: {E.source || meta.source} Every value here is the one on the {E.product || meta.product} cards; percentiles use the same rule as the cards. A blank is not tracked or not available, never zero. Hatched cells are under the stat's settle point.</p>

      {picker && (
        <StatPicker stats={statList} E={E} season={season}
          title={picker === 'col' ? 'Add a column' : picker === 'x' ? 'Across (x axis)' : picker === 'y' ? 'Up (y axis)' : 'Rank by'}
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
            const list = Array.isArray(st.cx) ? st.cx.slice() : []
            const clean = c.kind === 'blend' ? { name: c.name, kind: 'blend', pool: c.pool, parts: c.parts } : { name: c.name, kind: 'formula', expr: c.expr }
            let idx
            if (builder.idx != null) { list[builder.idx] = clean; idx = builder.idx } else { list.push(clean); idx = list.length - 1 }
            set({ cx: list.slice(0, 6), r: 'my' + (idx + 1) })
            setBuilder(null)
          }} />
      )}
    </div>
  )
}

function Field({ label, children }) {
  return <label className="lab-field"><span>{label}</span>{children}</label>
}

function ShareMenu({ onPick }) {
  const [open, setOpen] = useState(false)
  return (
    <span className="lab-sharewrap">
      <button type="button" className="lab-act" aria-expanded={open} onClick={() => setOpen(!open)}>Share image ▾</button>
      {open && (
        <span className="lab-menu" role="menu">
          {[['x', 'For X (1600×900)'], ['ig', 'For Instagram (1080×1350)'], ['sq', 'Square (1080×1080)']].map(([k, l]) => (
            <button key={k} type="button" role="menuitem" onClick={() => { setOpen(false); onPick(k) }}>{l}</button>
          ))}
        </span>
      )}
    </span>
  )
}

// ---- the table ---------------------------------------------------------------------------

function Table({ home, E, files, ranked, rank, cols, byKey, topN, display, pctOf, valOf, fmtOf, rowInfo, multi, season, sport, entity, win, onSort, onRemove, onAdd, onPick }) {
  const keys = [rank, ...cols]
  const top = ranked.slice(0, topN)
  const d0 = files[season]
  // Five-season sparkline of the rank stat (single season, players): the previous four seasons
  // load quietly after the table.
  const [hist, setHist] = useState({})
  const prev = useMemo(() => { const i = E.seasons.indexOf(season); return multi ? [] : E.seasons.slice(i + 1, i + 5).reverse() }, [season, multi, E.seasons])
  const custom = byKey.get(rank) && byKey.get(rank).custom
  useEffect(() => {
    if (custom || !prev.length) return
    let live = true
    Promise.all(prev.map((s) => loadSeason(sport, entity, s).catch(() => null))).then((arr) => {
      if (!live) return
      const out = {}
      arr.forEach((d, j) => { if (d) out[prev[j]] = { d, r: makeRanker(d, E.stats, {}) } })
      setHist(out)
    })
    return () => { live = false }
  }, [prev.join(), sport, entity, custom]) // eslint-disable-line react-hooks/exhaustive-deps
  const histIdx = useMemo(() => { const o = {}; for (const [s, h] of Object.entries(hist)) { const m = new Map(); h.d.id.forEach((id, i) => m.set(id + '|' + h.d.pos[i], i)); o[s] = m } return o }, [hist])
  // keyed by id and position: CFB lists a returner twice (his slot, and RET)
  const spark = (id, pos) => {
    if (custom) return null
    const pts = prev.map((s) => { const h = hist[s]; if (!h) return null; const i = histIdx[s].get(id + '|' + pos); return i == null ? null : h.r.pct(rank, i, home) })
    const i0 = d0 ? d0.id.findIndex((x, k) => x === id && d0.pos[k] === pos) : -1
    pts.push(i0 >= 0 ? makeRankerCache(files[season], E.stats).pct(rank, i0, home) : null)
    return pts
  }

  if (!top.length) return <p className="lab-empty">Nobody matches these filters.</p>
  const notTracked = (k) => { const s = byKey.get(k); return s && !s.custom && !trackedIn(s, multi || season) ? `${s.label} starts in ${s.since}` : null }
  const withheld = (k) => d0 && d0.wh && d0.wh[k]
  const lows = {}
  const lowOf = (s, k) => { const id = s + k; if (!lows[id]) lows[id] = lowSet(files[s], k, s === season ? win : 'season'); return lows[id] }
  const sparkOn = !E.noRange && !multi && !custom && prev.length > 0

  return (
    <div className="lab-tablewrap">
      <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true"><Defs /></svg>
      <table className="lab-table">
        <thead>
          <tr>
            <th className="lab-rk">#</th>
            <th className="lab-who">{(E.noun[0].toUpperCase() + E.noun.slice(1))}</th>
            {sparkOn && <th className="lab-sp" title={`${byKey.get(rank).label}, league percentile, last five seasons`}>5 yrs</th>}
            {keys.map((k, j) => {
              const s = byKey.get(k)
              const why = notTracked(k) || withheld(k)
              return (
                <th key={k} className={'lab-num' + (j === 0 ? ' on' : '')} title={(why ? why + '. ' : '') + (s.what || '')}>
                  <button type="button" onClick={() => j && onSort(k)} className="lab-thbtn">{s.label}{s.lower ? ' ↓' : ''}</button>
                  {j > 0 && <button type="button" className="lab-thx" aria-label={'Remove ' + s.label} onClick={() => onRemove(k)}>×</button>}
                </th>
              )
            })}
            {cols.length < MAX_COLS && <th className="lab-add"><button type="button" onClick={onAdd}>+ Stat</button></th>}
          </tr>
        </thead>
        <tbody>
          {top.map((r, n) => {
            const p = rowInfo(r)
            return (
              <tr key={p.id + r.s}>
                <td className="lab-rk">{n + 1}</td>
                <td className="lab-who">
                  <button type="button" className="lab-name" onClick={() => onPick(p)}>
                    <Face id={p.id} name={p.name} pos={p.pos} sport={sport} img={p.img} />
                    <span><b>{p.name}</b><small>{[p.team, p.pos, multi ? r.s : null, p.q ? null : 'under qualifying bar'].filter(Boolean).join(' · ')}</small></span>
                  </button>
                </td>
                {sparkOn && <td className="lab-sp"><Spark pts={spark(p.id, p.pos) || []} /></td>}
                {keys.map((k) => {
                  const s = byKey.get(k)
                  const v = valOf(r.s, k, r.i)
                  const pc = pctOf(r.s, k, r.i)
                  if (miss(v)) return <td key={k} className="lab-num"><span className="lab-na" title={notTracked(k) || withheld(k) || 'No value'}>—</span></td>
                  const low = !s.custom && lowOf(r.s, k).has(r.i)
                  const est = files[r.s].in_progress && files[r.s].est && files[r.s].est[k] && !miss(files[r.s].est[k][r.i]) && win === 'season'
                  const text = display === 'pct' ? (pc == null ? '—' : String(pc)) : fmtOf(k)(v, pc)
                  return (
                    <td key={k} className="lab-num">
                      <span className={'lab-cell' + (s.ctx ? ' ctx' : '') + (!s.ctx && pc != null && pc >= 72 && !low ? ' strong' : '')} title={pc != null ? `${ordinal(pc)} percentile${low ? ', small sample' : ''}` : ''}>
                        <span className="lab-fill" style={{ width: (pc || 0) + '%', background: s.ctx ? '#C2C0B6' : colorAt(pc) }} />
                        {low && <span className="lab-hatch" style={{ width: (pc || 0) + '%' }} />}
                        <span className="lab-v">{text}{est && <i className="lab-est" title="Still settling: ranked where it is likely to land">◆</i>}</span>
                      </span>
                    </td>
                  )
                })}
                {cols.length < MAX_COLS && <td />}
              </tr>
            )
          })}
        </tbody>
      </table>
      {ranked.length > topN && <p className="lab-faint lab-more-note">Showing {topN} of {ranked.length.toLocaleString()}. CSV has them all.</p>}
    </div>
  )
}

const rankerCache = new WeakMap()
function makeRankerCache(d, stats) { if (!rankerCache.has(d)) rankerCache.set(d, makeRanker(d, stats, {})); return rankerCache.get(d) }

function Face({ id, name, pos, sport, img }) {
  const [bad, setBad] = useState(false)
  const ini = name.split(' ').map((w) => w[0]).slice(0, 2).join('')
  const src = sport === 'nba' && /^\d+$/.test(id) ? `https://cdn.nba.com/headshots/nba/latest/260x190/${id}.png` : img || null
  if (!src || bad) return <span className="lab-face ini" style={{ background: POS_COLORS[pos] || '#4E535B' }} aria-hidden="true">{ini}</span>
  return <img className="lab-face" src={src} alt="" loading="lazy" onError={() => setBad(true)} />
}

// ---- charts ------------------------------------------------------------------------------

function ChartView({ home, posOnly, E, st, set, files, ranked, rank, byKey, pctOf, valOf, fmtOf, rowInfo, season, multi, sport, entity, setPicker, chartRef, onPick, rankers, cohortBySeason, title, poolLine }) {
  const [full, setFull] = useState(false)
  // ranked bars grow as the reader scrolls: 60 rows, then 120 more each time the end comes into view
  const [barsN, setBarsN] = useState(60)
  const moreRef = useRef(null)
  useEffect(() => { setBarsN(60) }, [rank, season, ranked.length])
  useEffect(() => {
    const el = moreRef.current
    if (!el) return
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setBarsN((n) => n + 120) }, { rootMargin: '600px 0px' })
    io.observe(el)
    return () => io.disconnect()
  })
  const types = E.chartTypes ? CHARTS.filter((c) => E.chartTypes.includes(c[0])) : CHARTS
  const ct = types.some((c) => c[0] === st.ct) ? st.ct : 'scatter'
  const posLegend = !posOnly && E.positions && E.positions.every((p) => POS_COLORS[p])
  const xk = byKey.has(st.x) ? st.x : (E.charts[0] || [])[0] || rank
  const yk = byKey.has(st.y) ? st.y : (E.charts[0] || [])[1] || rank
  const hl = new Set(st.hl || [])
  const stat = (k) => ({ ...byKey.get(k), fmt: fmtOf(k) })
  const [q, setQ] = useState('')
  const [boxRef, boxW] = useWidth()
  const width = Math.max(340, Math.min(1100, boxW || 860))
  const narrow = width < 600

  const cohortRows = useMemo(() => {
    const out = []
    for (const s of Object.keys(cohortBySeason)) for (const i of cohortBySeason[s]) out.push({ s, i })
    return out
  }, [cohortBySeason])

  const nameOf = (r) => { const p = rowInfo(r); return { ...p, short: short(p.name) + (multi ? " '" + r.s.slice(5) : ''), sub: [p.team, p.pos, multi ? r.s : null].filter(Boolean).join(' · ') } }

  let body = null
  if (ct === 'scatter') {
    const pts = cohortRows.map((r) => { const x = valOf(r.s, xk, r.i), y = valOf(r.s, yk, r.i); return miss(x) || miss(y) ? null : { ...nameOf(r), x, y } }).filter(Boolean)
    body = <>
      <Scatter svgRef={chartRef} width={width} height={narrow ? Math.round(width * 1.05) : Math.round(width * 0.6)} labelsN={narrow ? 6 : 10} pts={pts} xs={stat(xk)} ys={stat(yk)} xLabel={byKey.get(xk).label} yLabel={byKey.get(yk).label} highlight={hl} onPick={onPick} />
      {full && pts.length > 0 && (
        <ZoomScatter pts={pts} xs={stat(xk)} ys={stat(yk)} xLabel={byKey.get(xk).label} yLabel={byKey.get(yk).label} highlight={hl}
          title={title} sub={poolLine} sizeLabel={E.sizeLabel || 'Minutes played'}
          faceUrl={(p) => (sport === 'nba' && /^\d+$/.test(p.id) ? `https://cdn.nba.com/headshots/nba/latest/260x190/${p.id}.png` : p.img || null)}
          onPick={onPick} onClose={() => setFull(false)} />
      )}
    </>
  } else if (ct === 'bars') {
    // every row, loaded in pages as the reader scrolls; the share image takes the top 25
    const low = lowSet(files[season], rank)
    const toRow = (r) => ({ ...nameOf(r), v: r.v, pct: byKey.get(rank).ctx ? null : pctOf(r.s, rank, r.i), low: (r.s === season ? low : lowSet(files[r.s], rank)).has(r.i), tag: [rowInfo(r).team, rowInfo(r).pos, multi ? r.s : null].filter(Boolean).join(' · ') })
    const rows = ranked.slice(0, barsN).map(toRow)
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
    const pts = ranked.slice(0, 600).map((r) => ({ ...nameOf(r), x: r.v, pct: pctOf(r.s, rank, r.i) }))
    const auto = new Set([...hl, ...ranked.slice(0, 5).map((r) => rowInfo(r).id)])
    body = <Swarm svgRef={chartRef} width={width} height={narrow ? 320 : 260} pts={pts} stat={stat(rank)} highlight={auto} onPick={onPick} />
  } else if (ct === 'dumbbell') {
    const from = E.seasons.includes(st.s1) ? st.s1 : E.seasons[E.seasons.indexOf(season) + 1] || season
    const d1 = files[from]
    const r1 = rankers[from]
    const rows = []
    if (d1 && r1) {
      const ix = new Map(d1.id.map((id, i) => [id, i]))
      const c1 = r1.values(rank)
      for (const r of ranked) {
        const p = rowInfo(r)
        const j = ix.get(p.id)
        if (j == null || !c1 || miss(c1[j])) continue
        rows.push({ ...nameOf(r), a: c1[j], b: r.v })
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
  }

  // search to highlight
  const found = q.length > 1 ? cohortRows.map((r) => rowInfo(r)).filter((p) => p.name.toLowerCase().includes(q.toLowerCase())).slice(0, 6) : []

  return (
    <div ref={boxRef}>
      <div className="lab-charttypes" role="tablist" aria-label="Chart type">
        {types.map(([k, l, sub]) => (
          <button key={k} role="tab" aria-selected={ct === k} type="button" className={'lab-ctype' + (ct === k ? ' on' : '')} onClick={() => set({ ct: k === 'scatter' ? null : k, t: null })}>
            <b>{l}</b><small>{sub.replace('{Nouns}', plural(E.noun)[0].toUpperCase() + plural(E.noun).slice(1))}</small>
          </button>
        ))}
      </div>
      <div className="lab-inline">
        {ct === 'scatter' && <>
          <Field label="Across (x)"><button type="button" className="lab-statbtn" onClick={() => setPicker('x')}>{byKey.get(xk).label}<span aria-hidden="true">▾</span></button></Field>
          <Field label="Up (y)"><button type="button" className="lab-statbtn" onClick={() => setPicker('y')}>{byKey.get(yk).label}<span aria-hidden="true">▾</span></button></Field>
          <button type="button" className="lab-linkbtn" onClick={() => set({ x: yk, y: xk })}>Swap axes</button>
          <button type="button" className="lab-fullbtn" onClick={() => setFull(true)}><span aria-hidden="true">⤢</span> Full screen and zoom</button>
        </>}
        {ct !== 'trend' && (
          <div className="lab-hlsearch">
            <Field label="Highlight"><input type="search" value={q} placeholder="Find a name" onChange={(e) => setQ(e.target.value)} /></Field>
            {found.length > 0 && <div className="lab-found">{found.map((p) => <button key={p.id + p.season} type="button" onClick={() => { set({ hl: [...new Set([...(st.hl || []), p.id])] }); setQ('') }}>{p.name} <small>{p.team}</small></button>)}</div>}
          </div>
        )}
        {(st.hl || []).length > 0 && ct !== 'trend' && <button type="button" className="lab-linkbtn" onClick={() => set({ hl: null })}>Clear highlights</button>}
      </div>
      {ct === 'scatter' && <p className="lab-legend">{posLegend && Object.entries(POS_COLORS).map(([p, c]) => <span key={p}><i style={{ background: c }} />{p}</span>)}<span><i className="dash" />Median of the group shown</span></p>}
      {(ct === 'bars' || ct === 'swarm') && <p className="lab-legend"><span><i style={{ background: colorAt(10) }} />Low percentile</span><span><i style={{ background: colorAt(50) }} />Middle</span><span><i style={{ background: colorAt(90) }} />High</span>{ct === 'bars' && <span><i className="hatch" />Small sample</span>}</p>}
      {body}
    </div>
  )
}

function TrendView({ home, posOnly, E, st, set, sport, entity, rank, byKey, stat, season, chartRef, ranked, rowInfo, width, narrow }) {
  const [data, setData] = useState({})
  const svTop = useMemo(() => { // default: the three most valuable this season, not three small samples
    const d = data[season]; if (!d) return null
    const col = d.r.values(byKey.has('sv') ? 'sv' : rank); if (!col) return null
    return col.map((v, i) => [v, i]).filter(([v, i]) => !miss(v) && d.d.q[i] && (!posOnly || d.d.pos[i] === posOnly)).sort((a, b) => b[0] - a[0]).slice(0, 3).map(([, i]) => d.d.id[i])
  }, [data, season, posOnly]) // eslint-disable-line react-hooks/exhaustive-deps
  const ids = (st.hl && st.hl.length ? st.hl : svTop || ranked.slice(0, 3).map((r) => rowInfo(r).id)).slice(0, 6)
  const span = Math.min(E.seasons.length, toNum(st.yrs) || 10)
  const i0 = E.seasons.indexOf(season)
  const seasons = E.seasons.slice(i0, i0 + span).reverse()
  const [q, setQ] = useState('')
  useEffect(() => {
    let live = true
    Promise.all(seasons.map((s) => loadSeason(sport, entity, s).then((d) => [s, d]).catch(() => [s, null]))).then((arr) => {
      if (!live) return
      const o = {}
      for (const [s, d] of arr) if (d) o[s] = { d, r: makeRankerCache(d, E.stats), ix: new Map(d.id.map((id, i) => [id, i])) }
      setData(o)
    })
    return () => { live = false }
  }, [seasons.join(), sport, entity]) // eslint-disable-line react-hooks/exhaustive-deps
  const custom = byKey.get(rank).custom
  const names = {}
  const series = ids.map((id) => ({
    id,
    name: '',
    points: seasons.map((s) => {
      const h = data[s]; if (!h) return { season: s, v: null }
      const i = h.ix.get(id); if (i == null) return { season: s, v: null }
      names[id] = h.d.name[i]
      const col = custom ? null : h.r.values(rank)
      return { season: s, v: col ? col[i] : null, pct: custom ? null : h.r.pct(rank, i, home), low: (h.d.lo[rank] || []).includes(i) }
    }),
  })).map((s) => ({ ...s, name: names[s.id] || s.id }))
  // league median line, qualified players
  const med = { id: '_med', name: posOnly ? 'Median' : 'League median', dash: true, color: '#8B9099', points: seasons.map((s) => { const h = data[s]; if (!h || custom) return { season: s, v: null }; const col = h.r.values(rank); if (!col) return { season: s, v: null }; const a = []; col.forEach((v, i) => { if (h.d.q[i] && !miss(v) && (!posOnly || h.d.pos[i] === posOnly)) a.push(v) }); a.sort((x, y) => x - y); return { season: s, v: a.length ? a[Math.floor(a.length / 2)] : null } }) }
  const found = q.length > 1 && data[season] ? data[season].d.name.map((n, i) => [n, i]).filter(([n]) => n.toLowerCase().includes(q.toLowerCase())).slice(0, 6) : []
  if (custom) return <p className="lab-empty">Over time works on published stats. Pick one in Rank by.</p>
  return (
    <div>
      <div className="lab-inline">
        <Field label="Seasons"><select value={span} onChange={(e) => set({ yrs: e.target.value })}>{[5, 10, 15, 20, 30].map((n) => <option key={n} value={n}>Last {n}</option>)}</select></Field>
        <div className="lab-hlsearch">
          <Field label={`Add a ${E.noun}`}><input type="search" value={q} placeholder={`Find in ${season}`} onChange={(e) => setQ(e.target.value)} /></Field>
          {found.length > 0 && <div className="lab-found">{found.map(([n, i]) => <button key={i} type="button" onClick={() => { set({ hl: [...new Set([...ids, data[season].d.id[i]])].slice(0, 6) }); setQ('') }}>{n} <small>{data[season].d.team[i]}</small></button>)}</div>}
        </div>
        <span className="lab-tags">{ids.map((id) => <span key={id} className="lab-tag">{names[id] || id}<button type="button" aria-label="Remove" onClick={() => set({ hl: ids.filter((x) => x !== id) })}>×</button></span>)}</span>
      </div>
      <p className="lab-legend"><span><i className="dash grey" />{posOnly ? 'Median, qualified ' + (E.posNoun[posOnly] || posOnly) : `League median, qualified ${plural(E.noun)}`}</span><span><i className="hollow" />Small sample</span></p>
      <Trend svgRef={chartRef} width={width} height={narrow ? 380 : Math.round(width * 0.48)} series={[med, ...series]} seasons={seasons} stat={stat(rank)} />
    </div>
  )
}

// ---- stat picker -------------------------------------------------------------------------

function StatPicker({ stats, E, season, title, onClose, onPick }) {
  const [q, setQ] = useState('')
  const ref = useRef(null)
  useEffect(() => { if (ref.current) ref.current.focus(); const k = (e) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [onClose])
  const groups = {}
  const words = q.toLowerCase().split(/\s+/).filter(Boolean)
  for (const s of stats) {
    const hay = (s.label + ' ' + s.key + ' ' + (s.sub || '') + ' ' + (s.what || '')).toLowerCase()
    if (words.length && !words.every((w) => hay.includes(w))) continue
    const g = s.group === 'mine' ? 'Your stats' : (E.groups[s.group] || s.group) + (s.sub ? ' · ' + s.sub : '')
    ;(groups[g] || (groups[g] = [])).push(s)
  }
  return (
    <div className="lab-modal" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="lab-sheet">
        <div className="lab-sheet-h"><h2>{title}</h2><button type="button" className="lab-x" onClick={onClose} aria-label="Close">×</button></div>
        <input ref={ref} className="lab-search" type="search" placeholder={`Search ${stats.length} stats: "three", "rim", "turnover"…`} value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="lab-statlist">
          {Object.entries(groups).map(([g, list]) => (
            <div key={g} className="lab-sgroup">
              <h3>{g}</h3>
              {list.map((s) => {
                const off = !s.custom && !trackedIn(s, season)
                return (
                  <button key={s.key} type="button" className="lab-sopt" onClick={() => onPick(s.key)}>
                    <b>{s.label}{s.ctx && <em className="lab-ctx">context</em>}{off && <em className="lab-off">from {s.since}</em>}</b>
                    <small>{s.what}</small>
                  </button>
                )
              })}
            </div>
          ))}
          {!Object.keys(groups).length && <p className="lab-empty">No stat matches “{q}”.</p>}
        </div>
      </div>
    </div>
  )
}

// ---- make your own stat ------------------------------------------------------------------

function CustomBuilder({ init, stats, posOnly, onClose, onSave }) {
  const [kind, setKind] = useState(init.kind || 'blend')
  const [name, setName] = useState(init.name || '')
  const [pool, setPool] = useState(posOnly ? 'pos' : init.pool || 'league')
  const [parts, setParts] = useState(init.parts || [{ key: 'ts', w: 1 }, { key: 'usg', w: 1 }].filter((p) => stats.some((s) => s.key === p.key)))
  const [expr, setExpr] = useState(init.expr || '')
  const [q, setQ] = useState('')
  const byKey = new Map(stats.map((s) => [s.key, s]))
  let error = null
  if (kind === 'formula' && expr) { try { parseFormula(expr, (k) => byKey.has(k)) } catch (e) { error = e.message } }
  const can = name.trim() && (kind === 'blend' ? parts.length > 0 : expr && !error)
  const matches = q.length > 1 ? stats.filter((s) => (s.label + ' ' + s.key).toLowerCase().includes(q.toLowerCase())).slice(0, 8) : []
  return (
    <div className="lab-modal" role="dialog" aria-modal="true" aria-label="Make your own stat" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="lab-sheet">
        <div className="lab-sheet-h"><h2>Make your own stat</h2><button type="button" className="lab-x" onClick={onClose} aria-label="Close">×</button></div>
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
                  {stats.filter((s) => !s.ctx).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                </select>
                <input type="range" min="1" max="5" value={p.w} onChange={(e) => setParts(parts.map((x, j) => (j === i ? { ...x, w: +e.target.value } : x)))} aria-label="Weight" />
                <span className="lab-w">×{p.w}</span>
                <button type="button" className="lab-x" aria-label="Remove" onClick={() => setParts(parts.filter((_, j) => j !== i))}>×</button>
              </div>
            ))}
            {parts.length < 8 && <button type="button" className="lab-linkbtn" onClick={() => setParts([...parts, { key: stats.find((s) => !s.ctx).key, w: 1 }])}>+ Add a stat</button>}
            {!posOnly && <div className="lab-inline">
              <span className="lab-lab">Percentiles vs</span>
              <div className="lab-seg sm" role="group">
                <button type="button" className={pool === 'league' ? 'on' : ''} onClick={() => setPool('league')}>League</button>
                <button type="button" className={pool === 'pos' ? 'on' : ''} onClick={() => setPool('pos')}>Own position</button>
              </div>
            </div>}
          </>
        ) : (
          <>
            <p className="lab-faint">Arithmetic on the values: + − × ÷ and brackets, with stat keys. Example: <code>pts / tov</code> or <code>(ast + stl) * 2</code>.</p>
            <input className="lab-search" value={expr} placeholder="ast / tov" onChange={(e) => setExpr(e.target.value)} aria-label="Formula" />
            {error && <p className="lab-error">{error}</p>}
            <Field label="Look up a key"><input type="search" value={q} placeholder="Search stats" onChange={(e) => setQ(e.target.value)} /></Field>
            <div className="lab-keys">{matches.map((s) => <button key={s.key} type="button" onClick={() => { setExpr((expr ? expr + ' ' : '') + s.key); setQ('') }}><code>{s.key}</code> {s.label}</button>)}</div>
          </>
        )}
        <div className="lab-sheet-f">
          <button type="button" className="lab-act" onClick={onClose}>Cancel</button>
          <button type="button" className="lab-go" disabled={!can} onClick={() => onSave({ name: name.trim(), kind, pool, parts, expr })}>Save and rank by it</button>
        </div>
      </div>
    </div>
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
    <h2 className="lab-titleh">{value} <button type="button" className="lab-x" onClick={() => setEdit(true)} aria-label="Rename this view">rename</button></h2>
  )
}
