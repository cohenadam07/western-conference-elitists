// WCE Lab charts. Plain SVG, house style: one question per chart, colour on data and never
// alone (every mark that matters is labelled), no radar, pie or 3D.

import { useMemo, useState } from 'react'
import { colorAt, miss, ordinal } from './engine.js'

export const POS_COLORS = { Guard: '#22395A', Wing: '#C2A263', Big: '#BC3A2C', Forward: '#3E7A6E', Center: '#BC3A2C' }
const posColor = (p) => POS_COLORS[p] || '#22395A'
const INK = '#09090B', MUTED = '#52525B', FAINT = '#A1A1AA', LINE = '#ECECEE'
const MONO = '"Geist Mono", "IBM Plex Mono", ui-monospace, monospace'
const SANS = 'Geist, "IBM Plex Sans", system-ui, sans-serif'

function niceTicks(lo, hi, n = 5) {
  if (!(hi > lo)) return [lo]
  const span = hi - lo, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || 10 * mag
  const out = []
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) out.push(+t.toFixed(10))
  return out
}
const median = (a) => { const s = a.slice().sort((x, y) => x - y); const n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null }

function Tip({ tip }) {
  if (!tip) return null
  return (
    <div className="lab-tip" style={{ left: tip.x, top: tip.y }}>
      <b>{tip.title}</b>
      {tip.lines.map((l, i) => <div key={i}>{l}</div>)}
    </div>
  )
}

// Pick labels that do not collide: greedy, most important first.
// pad: room for a photo drawn over the dot (the page's scatter; the share image has none)
function placeLabels(cands, w, h, pad = 0) {
  const boxes = pad ? cands.map((c) => ({ x: c.x - pad, y: c.y - pad, w: 2 * pad, h: 2 * pad })) : []
  const out = []
  for (const c of cands) {
    const tw = c.text.length * 6.4 + 6, th = 14, o = 8 + pad
    const tries = pad
      ? [[o, 4], [-tw - o, 4], [o, -6], [o, 12], [-tw - o, -6], [-tw - o, 12], [-tw / 2, -12 - pad], [-tw / 2, 24 + pad], [-tw / 2, -26 - pad], [-tw / 2, 38 + pad]]
      : [[8, -6], [8, 12], [-tw - 8, -6], [-tw - 8, 12], [-tw / 2, -12], [-tw / 2, 24], [-tw / 2, -26], [-tw / 2, 38]]
    for (const [dx, dy] of tries) {
      const b = { x: c.x + dx, y: c.y + dy - 11, w: tw, h: th }
      if (b.x < 0 || b.x + b.w > w || b.y < 0 || b.y + b.h > h) continue
      if (boxes.some((o) => !(b.x + b.w < o.x || o.x + o.w < b.x || b.y + b.h < o.y || o.y + o.h < b.y))) continue
      boxes.push(b)
      out.push({ ...c, lx: c.x + dx, ly: c.y + dy })
      break
    }
  }
  return out
}

// ---- scatter: any stat against any stat -------------------------------------------------

export function Scatter({ pts, xs, ys, xLabel, yLabel, width = 860, height = 520, highlight = new Set(), onPick, labelsN = 10, svgRef, faceKind }) {
  const [tip, setTip] = useState(null)
  const m = { l: 58, r: 18, t: 30, b: 48 }
  const W = width - m.l - m.r, H = height - m.t - m.b
  const model = useMemo(() => {
    const X = pts.map((p) => p.x), Y = pts.map((p) => p.y)
    let x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y)
    const px = (x1 - x0) * 0.06 || 1, py = (y1 - y0) * 0.06 || 1
    x0 -= px; x1 += px; y0 -= py; y1 += py
    const mx = median(X), my = median(Y)
    const sx = (v) => m.l + ((v - x0) / (x1 - x0)) * W
    const sy = (v) => m.t + H - ((v - y0) / (y1 - y0)) * H
    // z-distance from the middle decides who gets a name
    const sdx = Math.sqrt(X.reduce((a, v) => a + (v - mx) ** 2, 0) / X.length) || 1
    const sdy = Math.sqrt(Y.reduce((a, v) => a + (v - my) ** 2, 0) / Y.length) || 1
    const ranked = pts.map((p) => ({ p, z: Math.hypot((p.x - mx) / sdx, (p.y - my) / sdy) })).sort((a, b) => b.z - a.z)
    const cands = [
      ...pts.filter((p) => highlight.has(p.id)),
      ...ranked.filter((r) => !highlight.has(r.p.id)).slice(0, labelsN).map((r) => r.p),
    ].map((p) => ({ x: sx(p.x), y: sy(p.y), text: p.short || p.name, id: p.id, img: p.img, pos: p.pos, p }))
    return { x0, x1, y0, y1, mx, my, sx, sy, labels: placeLabels(cands, width, height, faceKind ? 15 : 0) }
  }, [pts, highlight, labelsN, width, height, faceKind]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!pts.length) return <Empty text="No rows have both stats." />
  const { sx, sy } = model
  const xt = niceTicks(model.x0, model.x1), yt = niceTicks(model.y0, model.y1)
  return (
    <div className="lab-chartbox">
      <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} className="lab-svg" role="img" aria-label={`${yLabel} against ${xLabel}`}>
        {xt.map((t) => <g key={'x' + t}><line x1={sx(t)} x2={sx(t)} y1={m.t} y2={m.t + H} stroke={LINE} /><text x={sx(t)} y={m.t + H + 16} textAnchor="middle" fontFamily={MONO} fontSize="11" fill={FAINT}>{xs.fmt(t)}</text></g>)}
        {yt.map((t) => <g key={'y' + t}><line x1={m.l} x2={m.l + W} y1={sy(t)} y2={sy(t)} stroke={LINE} /><text x={m.l - 8} y={sy(t) + 4} textAnchor="end" fontFamily={MONO} fontSize="11" fill={FAINT}>{ys.fmt(t)}</text></g>)}
        <line x1={sx(model.mx)} x2={sx(model.mx)} y1={m.t} y2={m.t + H} stroke="#C2A263" strokeDasharray="4 4" strokeWidth="1.5" />
        <line x1={m.l} x2={m.l + W} y1={sy(model.my)} y2={sy(model.my)} stroke="#C2A263" strokeDasharray="4 4" strokeWidth="1.5" />
        <text x={m.l + W - 4} y={16} textAnchor="end" fontFamily={MONO} fontSize="10" fill={MUTED} letterSpacing=".08em">{(xs.lower ? '' : 'MORE ') + xLabel.toUpperCase().slice(0, 22) + ' →' + (xs.lower ? ' (LOWER IS BETTER)' : '')}</text>
        <text x={m.l + 6} y={16} fontFamily={MONO} fontSize="10" fill={MUTED} letterSpacing=".08em">{'↑ ' + yLabel.toUpperCase().slice(0, 26) + (ys.lower ? ' (LOWER IS BETTER)' : '')}</text>
        {pts.map((p) => {
          const hl = highlight.has(p.id)
          return (
            <circle key={p.id + p.season} cx={sx(p.x)} cy={sy(p.y)} r={hl ? 6.5 : 4.2} fill={posColor(p.pos)} fillOpacity={hl ? 1 : 0.62}
              stroke={hl ? INK : '#fff'} strokeWidth={hl ? 2 : 0.8} style={{ cursor: 'pointer' }}
              onMouseEnter={(e) => setTip({ x: e.nativeEvent.offsetX + 12, y: e.nativeEvent.offsetY + 12, title: p.name + (p.season ? ' · ' + p.season : ''), lines: [p.sub, `${xLabel}: ${xs.fmt(p.x)}`, `${yLabel}: ${ys.fmt(p.y)}`] })}
              onMouseLeave={() => setTip(null)} onClick={() => onPick && onPick(p)} />
          )
        })}
        {model.labels.map((l) => <text key={'l' + l.id} x={l.lx} y={l.ly} fontFamily={SANS} fontSize="11.5" fontWeight="600" fill={INK} stroke="#fff" strokeWidth="3" paintOrder="stroke">{l.text}</text>)}
        <text x={m.l + W / 2} y={height - 8} textAnchor="middle" fontFamily={SANS} fontSize="12" fontWeight="600" fill={INK}>{xLabel}</text>
        <text transform={`translate(14 ${m.t + H / 2}) rotate(-90)`} textAnchor="middle" fontFamily={SANS} fontSize="12" fontWeight="600" fill={INK}>{yLabel}</text>
      </svg>
      {faceKind && (
        <div className="lab-facelayer" aria-hidden="true">
          {model.labels.map((l) => (
            <span key={'f' + l.id} className={'lab-dotface' + (faceKind === 'team' ? ' team' : '')} style={{ left: (l.x / width) * 100 + '%', top: (l.y / height) * 100 + '%', borderColor: posColor(l.pos) }}
              onMouseEnter={(e) => { const r = e.currentTarget.parentNode.getBoundingClientRect(), b = e.currentTarget.getBoundingClientRect(); setTip({ x: b.left - r.left + 26, y: b.top - r.top + 22, title: l.p.name + (l.p.season ? ' · ' + l.p.season : ''), lines: [l.p.sub, `${xLabel}: ${xs.fmt(l.p.x)}`, `${yLabel}: ${ys.fmt(l.p.y)}`] }) }}
              onMouseLeave={() => setTip(null)} onClick={() => onPick && onPick(l.p)}>
              <svg viewBox="0 0 40 40">{faceKind === 'team' ? <path d="M20 8l10 4v8c0 6-4.4 10.4-10 12-5.6-1.6-10-6-10-12v-8z" fill="#D4D4D8" /> : <><circle cx="20" cy="15.5" r="7" fill="#D4D4D8" /><path d="M6 40c1.5-8.5 7-13 14-13s12.5 4.5 14 13z" fill="#D4D4D8" /></>}</svg>
              {l.img && <img src={l.img} alt="" loading="lazy" onError={(e) => e.currentTarget.remove()} />}
            </span>
          ))}
        </div>
      )}
      <Tip tip={tip} />
    </div>
  )
}

// ---- ranked bars ------------------------------------------------------------------------

export function Bars({ rows, stat, width = 860, onPick, svgRef, start = 0 }) {
  if (!rows.length) return <Empty text="Nobody in this group has a value." />
  // two lines a row: the name on top, the team under it, so a long name never runs into the team
  const narrow = width < 600
  const rowH = 38, m = { l: narrow ? 150 : 210, r: 64, t: 8, b: 8 }
  const height = m.t + m.b + rows.length * rowH
  const W = width - m.l - m.r
  const vals = rows.map((r) => r.v)
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals)
  const sx = (v) => m.l + ((v - lo) / (hi - lo || 1)) * W
  const fit = (s, px, size) => { const max = Math.floor(px / (size * 0.56)); return s.length > max ? s.slice(0, Math.max(1, max - 1)) + '…' : s }
  return (
    <div className="lab-chartbox">
      <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} className="lab-svg" role="img" aria-label={`Ranked by ${stat.label}`} data-rowh={rowH} data-top={m.t}>
        {rows.map((r, i) => {
          const y = m.t + i * rowH
          const x0 = sx(Math.min(0, r.v)), x1 = sx(Math.max(0, r.v))
          const room = m.l - 44
          return (
            <g key={r.id + (r.season || '') + (r.pos || '')} style={{ cursor: 'pointer' }} onClick={() => onPick && onPick(r)}>
              {i % 2 === 1 && <rect x={0} y={y} width={width} height={rowH} fill="#FAFAFA" />}
              <text x={8} y={y + 23} fontFamily={MONO} fontSize="11" fill={FAINT}>{start + i + 1}</text>
              <text x={40} y={y + 17} fontFamily={SANS} fontSize="12.5" fontWeight="600" fill={INK}>{fit(r.name, room, 12.5)}</text>
              {r.tag && <text x={40} y={y + 31} fontFamily={MONO} fontSize="10" fill={MUTED}>{fit(r.tag, room, 10)}</text>}
              <rect x={x0} y={y + 8} width={Math.max(2, x1 - x0)} height={rowH - 16} rx="2" fill={colorAt(r.pct)} />
              {r.low && <rect x={x0} y={y + 8} width={Math.max(2, x1 - x0)} height={rowH - 16} rx="2" fill="url(#labHatch)" />}
              <text x={x1 + 6} y={y + 23} fontFamily={MONO} fontSize="12" fontWeight="600" fill={INK}>{stat.fmt(r.v)}</text>
            </g>
          )
        })}
        <Defs />
      </svg>
    </div>
  )
}

export function Swarm({ pts, stat, width = 860, height = 260, highlight = new Set(), onPick, svgRef }) {
  const [tip, setTip] = useState(null)
  const m = { l: 24, r: 24, t: 28, b: 40 }
  const W = width - m.l - m.r
  const model = useMemo(() => {
    const vals = pts.map((p) => p.x)
    const lo = Math.min(...vals), hi = Math.max(...vals)
    const sx = (v) => m.l + ((v - lo) / (hi - lo || 1)) * W
    const r = pts.length > 300 ? 3 : 4.2
    const mid = m.t + (height - m.t - m.b) / 2
    const placed = []
    const order = pts.map((p, i) => ({ p, i, x: sx(p.x) })).sort((a, b) => a.x - b.x)
    for (const o of order) {
      let y = mid
      for (let k = 0; k < 400; k++) {
        const off = Math.ceil(k / 2) * (r * 1.05) * (k % 2 ? 1 : -1)
        y = mid + off
        if (!placed.some((q) => Math.abs(q.x - o.x) < 2 * r && Math.abs(q.y - y) < 2 * r)) break
      }
      placed.push({ ...o, y })
    }
    return { lo, hi, sx, r, placed }
  }, [pts, width, height]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!pts.length) return <Empty text="Nobody in this group has a value." />
  const ticks = niceTicks(model.lo, model.hi)
  const labels = placeLabels(model.placed.filter((o) => highlight.has(o.p.id)).map((o) => ({ x: o.x, y: o.y, text: o.p.short || o.p.name, id: o.p.id })), width, height)
  return (
    <div className="lab-chartbox">
      <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} className="lab-svg" role="img" aria-label={`Distribution of ${stat.label}`}>
        {ticks.map((t) => <g key={t}><line x1={model.sx(t)} x2={model.sx(t)} y1={m.t} y2={height - m.b} stroke={LINE} /><text x={model.sx(t)} y={height - m.b + 16} textAnchor="middle" fontFamily={MONO} fontSize="11" fill={FAINT}>{stat.fmt(t)}</text></g>)}
        {model.placed.map((o) => {
          const hl = highlight.has(o.p.id)
          return <circle key={o.p.id + (o.p.season || '')} cx={o.x} cy={o.y} r={hl ? model.r + 2.5 : model.r} fill={colorAt(o.p.pct)} stroke={hl ? INK : '#fff'} strokeWidth={hl ? 2 : 0.6} style={{ cursor: 'pointer' }}
            onMouseEnter={(e) => setTip({ x: e.nativeEvent.offsetX + 12, y: e.nativeEvent.offsetY + 12, title: o.p.name, lines: [o.p.sub, `${stat.label}: ${stat.fmt(o.p.x)}`, o.p.pct != null ? ordinal(o.p.pct) + ' percentile' : ''] })}
            onMouseLeave={() => setTip(null)} onClick={() => onPick && onPick(o.p)} />
        })}
        {labels.map((l) => <text key={l.id} x={l.lx} y={l.ly} fontFamily={SANS} fontSize="11.5" fontWeight="600" fill={INK} stroke="#fff" strokeWidth="3" paintOrder="stroke">{l.text}</text>)}
        <text x={width - m.r} y={16} textAnchor="end" fontFamily={MONO} fontSize="10" fill={MUTED} letterSpacing=".08em">{'HIGHER →' + (stat.lower ? ' (LOWER IS BETTER)' : '')}</text>
      </svg>
      <Tip tip={tip} />
    </div>
  )
}

// ---- dumbbell: then vs now --------------------------------------------------------------

export function Dumbbell({ rows, stat, fromLabel, toLabel, width = 860, onPick, svgRef }) {
  if (!rows.length) return <Empty text="Nobody has a value in both seasons." />
  const rowH = 26, m = { l: width < 600 ? 130 : 190, r: 56, t: 30, b: 10 }
  const height = m.t + m.b + rows.length * rowH
  const W = width - m.l - m.r
  const all = rows.flatMap((r) => [r.a, r.b])
  const lo = Math.min(...all), hi = Math.max(...all)
  const sx = (v) => m.l + ((v - lo) / (hi - lo || 1)) * W
  return (
    <div className="lab-chartbox">
      <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} className="lab-svg" role="img" aria-label={`${stat.label}, ${fromLabel} to ${toLabel}`}>
        <circle cx={m.l} cy={12} r="5" fill="#fff" stroke={MUTED} strokeWidth="2" /><text x={m.l + 10} y={16} fontFamily={MONO} fontSize="11" fill={MUTED}>{fromLabel}</text>
        <circle cx={m.l + 120} cy={12} r="5" fill={INK} /><text x={m.l + 130} y={16} fontFamily={MONO} fontSize="11" fill={MUTED}>{toLabel}</text>
        {rows.map((r, i) => {
          const y = m.t + i * rowH + 13
          const up = stat.lower ? r.b < r.a : r.b > r.a
          return (
            <g key={r.id} style={{ cursor: 'pointer' }} onClick={() => onPick && onPick(r)}>
              <text x={8} y={y + 4} fontFamily={SANS} fontSize="12.5" fontWeight="600" fill={INK}>{r.name.length > 22 ? r.name.slice(0, 21) + '…' : r.name}</text>
              <line x1={sx(r.a)} x2={sx(r.b)} y1={y} y2={y} stroke={up ? '#BC3A2C' : '#1C4E86'} strokeWidth="3" />
              <circle cx={sx(r.a)} cy={y} r="5" fill="#fff" stroke={MUTED} strokeWidth="2" />
              <circle cx={sx(r.b)} cy={y} r="5.5" fill={INK} />
              <text x={Math.max(sx(r.a), sx(r.b)) + 10} y={y + 4} fontFamily={MONO} fontSize="11.5" fontWeight="600" fill={up ? '#BC3A2C' : '#1C4E86'}>{(r.b - r.a >= 0 ? '+' : '−') + stat.fmt(Math.abs(r.b - r.a)).replace(/^[+−]/, '')}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

// ---- trend over seasons ------------------------------------------------------------------

const LINE_COLORS = ['#22395A', '#BC3A2C', '#C2A263', '#3A6B54', '#6B4E8C', '#1C4E86']

export function Trend({ series, seasons, stat, width = 860, height = 420, svgRef }) {
  const [tip, setTip] = useState(null)
  const m = { l: 52, r: width < 600 ? 96 : 130, t: 18, b: 40 }
  const W = width - m.l - m.r, H = height - m.t - m.b
  const vals = series.flatMap((s) => s.points.map((p) => p.v)).filter((v) => !miss(v))
  if (!vals.length) return <Empty text="Pick names to see their seasons." />
  let lo = Math.min(...vals), hi = Math.max(...vals)
  const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad
  const sx = (i) => m.l + (seasons.length < 2 ? W / 2 : (i / (seasons.length - 1)) * W)
  const sy = (v) => m.t + H - ((v - lo) / (hi - lo)) * H
  const yt = niceTicks(lo, hi)
  const every = Math.max(1, Math.ceil(seasons.length / 10))
  // End labels: spread apart so tied or close finishes stay readable (14px apart, inside the plot).
  const ends = series.map((s, k) => {
    const pts = s.points.map((p) => ({ ...p, i: seasons.indexOf(p.season) })).filter((p) => p.i >= 0 && !miss(p.v))
    const last = pts[pts.length - 1]
    return last ? { k, x: sx(last.i), y0: sy(last.v), y: sy(last.v) } : null
  }).filter(Boolean)
  const GAP = 14
  ends.sort((a, b) => a.x - b.x || a.y0 - b.y0)
  for (let j = 1; j < ends.length; j++) {
    const p = ends[j - 1], e = ends[j]
    if (Math.abs(e.x - p.x) < 90 && e.y < p.y + GAP) e.y = p.y + GAP
  }
  const over = ends.length ? Math.max(...ends.map((e) => e.y)) - (m.t + H + 4) : 0
  if (over > 0) ends.forEach((e) => { e.y -= over })
  const endAt = {}
  ends.forEach((e) => { endAt[e.k] = e.y })
  return (
    <div className="lab-chartbox">
      <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} className="lab-svg" role="img" aria-label={`${stat.label} by season`}>
        <Defs />
        {yt.map((t) => <g key={t}><line x1={m.l} x2={m.l + W} y1={sy(t)} y2={sy(t)} stroke={LINE} /><text x={m.l - 8} y={sy(t) + 4} textAnchor="end" fontFamily={MONO} fontSize="11" fill={FAINT}>{stat.fmt(t)}</text></g>)}
        {seasons.map((s, i) => (i % every === 0 || i === seasons.length - 1) && <text key={s} x={sx(i)} y={m.t + H + 18} textAnchor="middle" fontFamily={MONO} fontSize="10.5" fill={FAINT}>{s}</text>)}
        {series.map((s, k) => {
          const c = s.color || LINE_COLORS[k % LINE_COLORS.length]
          const pts = s.points.map((p) => ({ ...p, i: seasons.indexOf(p.season) })).filter((p) => p.i >= 0 && !miss(p.v))
          let d = ''
          pts.forEach((p, j) => { const prev = pts[j - 1]; d += (prev && prev.i === p.i - 1 ? 'L' : 'M') + sx(p.i) + ' ' + sy(p.v) + ' ' })
          const last = pts[pts.length - 1]
          return (
            <g key={s.id}>
              <path d={d} fill="none" stroke={c} strokeWidth={s.dash ? 2 : 2.6} strokeDasharray={s.dash ? '5 4' : undefined} />
              {pts.map((p) => <circle key={p.season} cx={sx(p.i)} cy={sy(p.v)} r="4" fill={p.low ? '#fff' : c} stroke={c} strokeWidth="2"
                onMouseEnter={(e) => setTip({ x: e.nativeEvent.offsetX + 12, y: e.nativeEvent.offsetY + 12, title: s.name + ' · ' + p.season, lines: [`${stat.label}: ${stat.fmt(p.v)}`, p.pct != null ? ordinal(p.pct) + ' percentile' : '', p.low ? 'small sample' : ''] })}
                onMouseLeave={() => setTip(null)} />)}
              {last && Math.abs(endAt[k] - sy(last.v)) > 2 && <line x1={sx(last.i) + 5} y1={sy(last.v)} x2={sx(last.i) + 9} y2={endAt[k]} stroke={c} strokeWidth="1" />}
              {last && <text x={sx(last.i) + 10} y={endAt[k] + 4} fontFamily={SANS} fontSize="12" fontWeight="600" fill={c}>{s.name.length > 16 ? s.name.slice(0, 15) + '…' : s.name}</text>}
            </g>
          )
        })}
      </svg>
      <Tip tip={tip} />
    </div>
  )
}

export function Defs() {
  return (
    <defs>
      <pattern id="labHatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <line x1="0" y1="0" x2="0" y2="6" stroke="rgba(20,26,32,.22)" strokeWidth="3" />
      </pattern>
    </defs>
  )
}

function Empty({ text }) {
  return <div className="lab-empty">{text}</div>
}

// Sparkline for a table row: percentiles across recent seasons.
export function Spark({ pts, width = 74, height = 22 }) {
  // only the seasons he has, spread across the width: a rookie is one dot, a third-year two
  // segments. Missing seasons are left out, never drawn as zero.
  const ok = pts.filter((p) => p != null)
  if (!ok.length) return <span className="lab-na">—</span>
  const sx = (i) => (ok.length === 1 ? width - 4 : 4 + (i / (ok.length - 1)) * (width - 8))
  const sy = (v) => height - 3 - (v / 100) * (height - 6)
  const d = ok.map((v, i) => (i ? 'L' : 'M') + sx(i).toFixed(1) + ' ' + sy(v).toFixed(1)).join(' ')
  const last = ok[ok.length - 1]
  return (
    <svg width={width} height={height} aria-hidden="true">
      <line x1="0" x2={width} y1={sy(50)} y2={sy(50)} stroke={LINE} strokeDasharray="2 2" />
      {ok.length > 1 && <path d={d} fill="none" stroke={MUTED} strokeWidth="1.5" />}
      <circle cx={sx(ok.length - 1)} cy={sy(last)} r="2.8" fill={colorAt(last)} />
    </svg>
  )
}
