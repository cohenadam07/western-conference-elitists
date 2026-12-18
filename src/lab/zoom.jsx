// WCE Lab full-screen scatter: zoom and pan smoothly, and the closer you get the more it shows.
//   zoomed out  dots by position, the outliers named
//   ~2x         faces fade in (each row's own Savant photo; a silhouette where it has none) and more names fit
//   ~4x         bubbles grow to their minutes played (area, not radius), with the values beside
// Drawn on a canvas so it stays smooth with every player on screen. The view eases toward its
// target every frame (wheel, pinch, buttons), and dragging moves it directly.

import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { miss } from './engine.js'

const POS = { Guard: '#22395A', Wing: '#C2A263', Big: '#BC3A2C', Forward: '#3E7A6E', Center: '#BC3A2C' }
const BG = '#FFFFFF', INK = '#09090B', MUTED = '#52525B', FAINT = '#A1A1AA', LINE = '#ECECEE', GOLD = '#C2A263'
const MONO = '"Geist Mono", "IBM Plex Mono", ui-monospace, monospace'
const SANS = 'Geist, "IBM Plex Sans", system-ui, sans-serif'
const K_MAX = 60
const PAN_KEYS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1], a: [-1, 0], d: [1, 0], w: [0, 1], s: [0, -1], A: [-1, 0], D: [1, 0], W: [0, 1], S: [0, -1] }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v))
const ease = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t) }

function niceTicks(lo, hi, n) {
  if (!(hi > lo)) return [lo]
  const span = hi - lo, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || 10 * mag
  const out = []
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) out.push(+t.toFixed(10))
  return out
}
const median = (a) => { const s = a.slice().sort((x, y) => x - y); const n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null }

// One shared image cache across opens: a face loads once per visit.
const faces = new Map()
function faceOf(p, faceUrl, onLoad) {
  const url = faceUrl ? faceUrl(p) : null
  if (!url) return null
  let f = faces.get(url)
  if (!f) {
    const img = new Image()
    f = { img, ok: false, bad: false }
    img.decoding = 'async'
    img.onload = () => { f.ok = true; onLoad() }
    img.onerror = () => { f.bad = true }
    img.src = url
    faces.set(url, f)
  }
  return f.ok ? f.img : null
}

export function ZoomScatter({ pts, xs, ys, xLabel, yLabel, title, sub, sizeLabel, faceUrl, highlight = new Set(), onPick, onClose }) {
  const wrapRef = useRef(null)
  const canvasRef = useRef(null)
  const [tip, setTip] = useState(null)
  const [hud, setHud] = useState({ k: 1 })
  const S = useRef(null)

  // fixed model: domain, medians, sizes, importance order
  if (!S.current || S.current.pts !== pts) {
    const X = pts.map((p) => p.x), Y = pts.map((p) => p.y)
    let x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y)
    const px = (x1 - x0) * 0.06 || 1, py = (y1 - y0) * 0.06 || 1
    x0 -= px; x1 += px; y0 -= py; y1 += py
    const mx = median(X), my = median(Y)
    const sdx = Math.sqrt(X.reduce((a, v) => a + (v - mx) ** 2, 0) / X.length) || 1
    const sdy = Math.sqrt(Y.reduce((a, v) => a + (v - my) ** 2, 0) / Y.length) || 1
    const maxSize = Math.max(1, ...pts.map((p) => (miss(p.size) ? 0 : p.size)))
    const order = pts.map((p, i) => ({ i, z: (highlight.has(p.id) ? 100 : 0) + Math.hypot((p.x - mx) / sdx, (p.y - my) / sdy) })).sort((a, b) => b.z - a.z).map((o) => o.i)
    const view = { k: 1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 }
    S.current = { pts, x0, x1, y0, y1, mx, my, maxSize, order, cur: { ...view }, tgt: { ...view }, keys: new Set(), fast: false, panRaf: 0, panLast: 0, w: 0, h: 0, dirty: true, raf: 0, last: 0, drag: null, pointers: new Map(), pinch: null }
  }

  const M = { l: 64, r: 24, t: 24, b: 52 }
  const geo = (v) => {
    const s = S.current
    const W = s.w - M.l - M.r, H = s.h - M.t - M.b
    const spanX = (s.x1 - s.x0) / v.k, spanY = (s.y1 - s.y0) / v.k
    return {
      W, H, spanX, spanY,
      sx: (x) => M.l + ((x - v.cx) / spanX + 0.5) * W,
      sy: (y) => M.t + (0.5 - (y - v.cy) / spanY) * H,
      dx: (px) => v.cx + ((px - M.l) / W - 0.5) * spanX,
      dy: (py) => v.cy - ((py - M.t) / H - 0.5) * spanY,
    }
  }
  const clampView = (v) => {
    const s = S.current
    v.k = clamp(v.k, 1, K_MAX)
    const hx = (s.x1 - s.x0) / v.k / 2, hy = (s.y1 - s.y0) / v.k / 2
    v.cx = clamp(v.cx, s.x0 + hx, s.x1 - hx)
    v.cy = clamp(v.cy, s.y0 + hy, s.y1 - hy)
    return v
  }

  // radius of a point at zoom k: dot, then face, then minutes bubble
  const radius = (p, k) => {
    const s = S.current
    // phones get smaller marks: the same zoom shows the same crowding on any screen
    const sc = clamp(Math.min(s.w, s.h) / 800, 0.6, 1)
    const faceT = ease((k - 1.6) / 1.6), sizeT = ease((k - 3.2) / 2.4)
    const dot = (4.5 + faceT * 11) * (faceT > 0 ? sc : 1)
    if (sizeT <= 0 || miss(p.size)) return { r: dot, faceT, sizeT }
    const bub = (7 + Math.sqrt(p.size / s.maxSize) * (24 + Math.min(k, 14) * 2.4)) * sc
    return { r: dot + (bub - dot) * sizeT, faceT, sizeT }
  }

  const draw = useCallback(() => {
    const s = S.current
    const cv = canvasRef.current
    if (!cv || !s.w) return
    const dpr = window.devicePixelRatio || 1
    const ctx = cv.getContext('2d')
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    const v = s.cur
    const g = geo(v)
    ctx.fillStyle = BG
    ctx.fillRect(0, 0, s.w, s.h)

    // grid and axes, recomputed for what is on screen
    const vx0 = v.cx - g.spanX / 2, vx1 = v.cx + g.spanX / 2, vy0 = v.cy - g.spanY / 2, vy1 = v.cy + g.spanY / 2
    ctx.font = `11px ${MONO}`
    ctx.lineWidth = 1
    for (const t of niceTicks(vx0, vx1, Math.max(3, Math.round(g.W / 140)))) {
      const x = Math.round(g.sx(t)) + 0.5
      ctx.strokeStyle = LINE; ctx.beginPath(); ctx.moveTo(x, M.t); ctx.lineTo(x, M.t + g.H); ctx.stroke()
      ctx.fillStyle = FAINT; ctx.textAlign = 'center'; ctx.fillText(xs.fmt(t), x, M.t + g.H + 18)
    }
    for (const t of niceTicks(vy0, vy1, Math.max(3, Math.round(g.H / 110)))) {
      const y = Math.round(g.sy(t)) + 0.5
      ctx.strokeStyle = LINE; ctx.beginPath(); ctx.moveTo(M.l, y); ctx.lineTo(M.l + g.W, y); ctx.stroke()
      ctx.fillStyle = FAINT; ctx.textAlign = 'right'; ctx.fillText(ys.fmt(t), M.l - 8, y + 4)
    }
    ctx.setLineDash([4, 4]); ctx.strokeStyle = GOLD; ctx.lineWidth = 1.5
    ctx.beginPath(); ctx.moveTo(g.sx(s.mx), M.t); ctx.lineTo(g.sx(s.mx), M.t + g.H); ctx.moveTo(M.l, g.sy(s.my)); ctx.lineTo(M.l + g.W, g.sy(s.my)); ctx.stroke()
    ctx.setLineDash([])
    ctx.fillStyle = MUTED; ctx.font = `600 12px ${SANS}`; ctx.textAlign = 'center'
    ctx.fillText(xLabel + (xs.lower ? '  (lower is better)' : ''), M.l + g.W / 2, s.h - 12)
    ctx.save(); ctx.translate(16, M.t + g.H / 2); ctx.rotate(-Math.PI / 2); ctx.fillText(yLabel + (ys.lower ? '  (lower is better)' : ''), 0, 0); ctx.restore()

    // points inside the plot
    ctx.save()
    ctx.beginPath(); ctx.rect(M.l, M.t, g.W, g.H); ctx.clip()
    const vis = []
    for (const i of s.order) {
      const p = pts[i]
      const x = g.sx(p.x), y = g.sy(p.y)
      const R = radius(p, v.k)
      if (x < M.l - R.r || x > M.l + g.W + R.r || y < M.t - R.r || y > M.t + g.H + R.r) continue
      vis.push({ p, x, y, ...R })
    }
    // big bubbles first so small ones sit on top
    const drawOrder = vis.slice().sort((a, b) => b.r - a.r)
    const faceBudget = 260
    let facesDrawn = 0
    for (const o of drawOrder) {
      const col = POS[o.p.pos] || '#22395A'
      const hl = highlight.has(o.p.id)
      ctx.globalAlpha = o.sizeT > 0 ? 0.92 : 1
      ctx.beginPath(); ctx.arc(o.x, o.y, o.r, 0, Math.PI * 2)
      ctx.fillStyle = o.faceT > 0 ? '#E9E6DE' : col
      ctx.fill()
      if (o.faceT > 0.02 && facesDrawn < faceBudget) {
        const img = faceOf(o.p, faceUrl, () => { s.dirty = true; kick() })
        ctx.save(); ctx.beginPath(); ctx.arc(o.x, o.y, o.r - 1, 0, Math.PI * 2); ctx.clip()
        ctx.globalAlpha = o.faceT
        if (img) {
          // headshots carry the face high and centred: crop the top square around it
          const sw = Math.min(img.naturalWidth, img.naturalHeight * 0.92), sxp = (img.naturalWidth - sw) / 2
          ctx.drawImage(img, sxp, 0, sw, sw, o.x - o.r, o.y - o.r * 0.95, o.r * 2, o.r * 2)
        } else {
          // no photo on the row's own page: a plain silhouette, never initials
          ctx.fillStyle = '#F4F4F5'; ctx.fillRect(o.x - o.r, o.y - o.r, o.r * 2, o.r * 2)
          ctx.fillStyle = '#D4D4D8'
          ctx.beginPath(); ctx.arc(o.x, o.y - o.r * 0.22, o.r * 0.36, 0, Math.PI * 2); ctx.fill()
          ctx.beginPath(); ctx.ellipse(o.x, o.y + o.r * 0.82, o.r * 0.72, o.r * 0.6, 0, 0, Math.PI * 2); ctx.fill()
        }
        ctx.restore()
        facesDrawn++
      }
      ctx.globalAlpha = 1
      ctx.lineWidth = hl ? 3 : o.faceT > 0 ? 2 : 1
      ctx.strokeStyle = hl ? INK : o.faceT > 0 ? col : '#fff'
      ctx.beginPath(); ctx.arc(o.x, o.y, o.r, 0, Math.PI * 2); ctx.stroke()
    }
    ctx.restore()

    // names: most unusual first, as many as fit; with values once the bubbles are up
    const boxes = []
    const maxLabels = Math.round(10 + (v.k - 1) * 14)
    let n = 0
    ctx.textAlign = 'left'
    for (const o of vis) {
      if (n >= maxLabels) break
      if (o.x < M.l || o.x > M.l + g.W || o.y < M.t || o.y > M.t + g.H) continue
      const detail = o.sizeT > 0.5
      const t1 = detail ? o.p.name : o.p.short || o.p.name
      const t2 = detail ? `${xs.fmt(o.p.x)} · ${ys.fmt(o.p.y)}${miss(o.p.size) ? '' : ' · ' + Math.round(o.p.size).toLocaleString() + ' ' + (sizeLabel || '').toLowerCase()}` : null
      ctx.font = `600 ${detail ? 13 : 11.5}px ${SANS}`
      const w1 = ctx.measureText(t1).width
      ctx.font = `11px ${MONO}`
      const w2 = t2 ? ctx.measureText(t2).width : 0
      const tw = Math.max(w1, w2) + 8, th = t2 ? 32 : 16
      const tries = [[o.r + 5, -th / 2], [-o.r - 5 - tw, -th / 2], [-tw / 2, -o.r - 4 - th], [-tw / 2, o.r + 4]]
      for (const [ox, oy] of tries) {
        const b = { x: o.x + ox, y: o.y + oy, w: tw, h: th }
        if (b.x < M.l || b.x + b.w > M.l + g.W || b.y < M.t || b.y + b.h > M.t + g.H) continue
        if (boxes.some((q) => !(b.x + b.w < q.x || q.x + q.w < b.x || b.y + b.h < q.y || q.y + q.h < b.y))) continue
        if (vis.some((q) => q !== o && q.r > 3 && q.x > b.x - q.r * 0.3 && q.x < b.x + b.w + q.r * 0.3 && q.y > b.y - q.r * 0.3 && q.y < b.y + b.h + q.r * 0.3) && n > 6) continue
        boxes.push(b)
        ctx.fillStyle = 'rgba(246,244,239,.86)'; ctx.fillRect(b.x, b.y, b.w, b.h)
        ctx.fillStyle = INK; ctx.font = `600 ${detail ? 13 : 11.5}px ${SANS}`; ctx.fillText(t1, b.x + 4, b.y + 12)
        if (t2) { ctx.fillStyle = MUTED; ctx.font = `11px ${MONO}`; ctx.fillText(t2, b.x + 4, b.y + 27) }
        n++
        break
      }
    }
    s.vis = vis
  }, [pts, xs, ys, xLabel, yLabel, sizeLabel, faceUrl, highlight]) // eslint-disable-line react-hooks/exhaustive-deps

  // animation: ease cur toward tgt; stop when there
  const tick = useCallback((now) => {
    const s = S.current
    s.raf = 0
    const dt = Math.min(64, now - (s.last || now))
    s.last = now
    const a = 1 - Math.exp(-dt / 70)
    const c = s.cur, t = s.tgt
    const lk = Math.log(c.k) + (Math.log(t.k) - Math.log(c.k)) * a
    c.k = Math.exp(lk)
    c.cx += (t.cx - c.cx) * a
    c.cy += (t.cy - c.cy) * a
    const done = Math.abs(Math.log(t.k / c.k)) < 1e-3 && Math.abs(t.cx - c.cx) < (S.current.x1 - S.current.x0) * 1e-5 && Math.abs(t.cy - c.cy) < (S.current.y1 - S.current.y0) * 1e-5
    if (done) Object.assign(c, t)
    draw()
    s.dirty = false
    if (!done) s.raf = requestAnimationFrame(tick)
    else { s.last = 0; setHud({ k: c.k }) }
  }, [draw])
  const kick = useCallback(() => { const s = S.current; if (!s.raf) s.raf = requestAnimationFrame(tick) }, [tick])

  // size the canvas to the screen
  useEffect(() => {
    const el = wrapRef.current, cv = canvasRef.current
    const fit = () => {
      const r = el.getBoundingClientRect(), dpr = window.devicePixelRatio || 1
      const s = S.current
      s.w = r.width; s.h = r.height
      cv.width = Math.round(r.width * dpr); cv.height = Math.round(r.height * dpr)
      cv.style.width = r.width + 'px'; cv.style.height = r.height + 'px'
      draw()
    }
    fit()
    const ro = new ResizeObserver(fit)
    ro.observe(el)
    return () => { ro.disconnect(); cancelAnimationFrame(S.current.raf); S.current.raf = 0 }
  }, [draw])

  // full screen, Esc closes, no page scroll underneath
  useEffect(() => {
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const root = wrapRef.current && wrapRef.current.parentElement
    if (root && root.requestFullscreen && !document.fullscreenElement) root.requestFullscreen().catch(() => {})
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
      if (e.key === '+' || e.key === '=') zoomBy(1.6)
      if (e.key === '-' || e.key === '_') zoomBy(1 / 1.6)
      if (e.key === '0') reset()
      const dir = PAN_KEYS[e.key]
      if (dir) {
        e.preventDefault()
        const s = S.current
        s.keys.add(e.key)
        s.fast = e.shiftKey
        if (!s.panRaf) { s.panLast = 0; s.panRaf = requestAnimationFrame(pan) }
      }
    }
    const onKeyUp = (e) => { const s = S.current; s.keys.delete(e.key); s.fast = e.shiftKey }
    const onBlur = () => S.current.keys.clear()
    const onFs = () => { if (!document.fullscreenElement) onClose() }
    window.addEventListener('keydown', onKey)
    window.addEventListener('keyup', onKeyUp)
    window.addEventListener('blur', onBlur)
    document.addEventListener('fullscreenchange', onFs)
    return () => {
      window.removeEventListener('keyup', onKeyUp)
      window.removeEventListener('blur', onBlur)
      cancelAnimationFrame(S.current.panRaf); S.current.panRaf = 0
      document.body.style.overflow = prev
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('fullscreenchange', onFs)
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const zoomAt = (px, py, f) => {
    const s = S.current
    const g0 = geo(s.tgt)
    const ax = g0.dx(px), ay = g0.dy(py)
    const v = { ...s.tgt, k: clamp(s.tgt.k * f, 1, K_MAX) }
    const g1 = geo(v)
    v.cx += ax - g1.dx(px); v.cy += ay - g1.dy(py)
    s.tgt = clampView(v)
    kick()
  }
  // arrow keys (or WASD) glide the view while held: about 70% of the screen a second, Shift
  // doubles it. Moving the target each frame lets the usual easing keep it smooth.
  const pan = (now) => {
    const s = S.current
    s.panRaf = 0
    if (!s.keys.size) return
    const dt = s.panLast ? Math.min(50, now - s.panLast) : 16
    s.panLast = now
    let dx = 0, dy = 0
    for (const k of s.keys) { const d = PAN_KEYS[k]; if (d) { dx += d[0]; dy += d[1] } }
    const g = geo(s.tgt)
    const sp = (s.fast ? 1.4 : 0.7) * dt / 1000
    s.tgt = clampView({ ...s.tgt, cx: s.tgt.cx + dx * g.spanX * sp, cy: s.tgt.cy + dy * g.spanY * sp })
    kick()
    setTip(null)
    s.panRaf = requestAnimationFrame(pan)
  }
  const zoomBy = (f) => { const s = S.current; zoomAt(M.l + (s.w - M.l - M.r) / 2, M.t + (s.h - M.t - M.b) / 2, f) }
  const reset = () => { const s = S.current; s.tgt = clampView({ k: 1, cx: (s.x0 + s.x1) / 2, cy: (s.y0 + s.y1) / 2 }); kick() }

  // wheel must be non-passive to stop the page zooming
  useEffect(() => {
    const cv = canvasRef.current
    const onWheel = (e) => {
      e.preventDefault()
      const r = cv.getBoundingClientRect()
      const d = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY
      zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-d * (e.ctrlKey ? 0.01 : 0.0022)))
    }
    cv.addEventListener('wheel', onWheel, { passive: false })
    return () => cv.removeEventListener('wheel', onWheel)
  }) // eslint-disable-line react-hooks/exhaustive-deps

  const hit = (px, py) => {
    const s = S.current
    if (!s.vis) return null
    let best = null, bd = Infinity
    for (const o of s.vis) { const d = Math.hypot(o.x - px, o.y - py); if (d <= Math.max(o.r, 8) && d < bd) { bd = d; best = o } }
    return best
  }
  const local = (e) => { const r = canvasRef.current.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
  const onDown = (e) => {
    const s = S.current
    canvasRef.current.setPointerCapture(e.pointerId)
    const [px, py] = local(e)
    s.pointers.set(e.pointerId, [px, py])
    if (s.pointers.size === 2) {
      const [a, b] = [...s.pointers.values()]
      s.pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]) }
      s.drag = null
    } else s.drag = { px, py, moved: 0 }
  }
  const onMove = (e) => {
    const s = S.current
    const [px, py] = local(e)
    if (s.pointers.has(e.pointerId)) s.pointers.set(e.pointerId, [px, py])
    if (s.pinch && s.pointers.size === 2) {
      const [a, b] = [...s.pointers.values()]
      const d = Math.hypot(a[0] - b[0], a[1] - b[1])
      zoomAt((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, d / (s.pinch.d || d))
      s.pinch.d = d
      return
    }
    if (s.drag) {
      const g = geo(s.cur)
      const ddx = px - s.drag.px, ddy = py - s.drag.py
      s.drag.moved += Math.abs(ddx) + Math.abs(ddy)
      s.drag.px = px; s.drag.py = py
      const v = clampView({ k: s.tgt.k, cx: s.tgt.cx - (ddx / g.W) * g.spanX, cy: s.tgt.cy + (ddy / g.H) * g.spanY })
      s.tgt = v
      s.cur.cx = v.cx; s.cur.cy = v.cy
      kick()
      setTip(null)
      return
    }
    const o = hit(px, py)
    setTip(o ? { x: px, y: py, p: o.p } : null)
    canvasRef.current.style.cursor = o ? 'pointer' : 'grab'
  }
  const onUp = (e) => {
    const s = S.current
    s.pointers.delete(e.pointerId)
    if (s.pointers.size < 2) s.pinch = null
    if (s.drag && s.drag.moved < 4) {
      const [px, py] = local(e)
      const o = hit(px, py)
      if (o && onPick) onPick(o.p)
    }
    s.drag = null
  }
  const onDouble = (e) => { const [px, py] = local(e); zoomAt(px, py, 2.2) }

  const stage = hud.k < 1.6 ? 'Zoom in to see faces' : hud.k < 3.2 ? 'Keep going: bubbles grow to ' + (sizeLabel || 'minutes').toLowerCase() : 'Bubble size: ' + (sizeLabel || 'minutes played').toLowerCase()
  // drawn at the top of the page so it covers the screen, not the Lab's animated page wrapper
  return createPortal(
    <div className="lab lab-zoom" role="dialog" aria-modal="true" aria-label={title}>
      <div className="lab-zoom-h">
        <div>
          <h2>{title}</h2>
          {sub && <p>{sub}</p>}
        </div>
        <div className="lab-zoom-ctl">
          <button type="button" onClick={() => zoomBy(1 / 1.8)} aria-label="Zoom out">−</button>
          <span className="lab-zoom-k">{hud.k.toFixed(hud.k < 10 ? 1 : 0)}×</span>
          <button type="button" onClick={() => zoomBy(1.8)} aria-label="Zoom in">+</button>
          <button type="button" onClick={reset}>Reset</button>
          <button type="button" className="lab-zoom-x" onClick={onClose} aria-label="Close full screen">✕</button>
        </div>
      </div>
      <div className="lab-zoom-stage" ref={wrapRef}>
        <canvas ref={canvasRef} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp} onPointerLeave={() => setTip(null)} onDoubleClick={onDouble} style={{ touchAction: 'none', cursor: 'grab' }} />
        {tip && (
          <div className="lab-tip" style={{ left: tip.x + 14, top: tip.y + 14 }}>
            <b>{tip.p.name}</b>
            <div>{[tip.p.team, tip.p.pos].filter(Boolean).join(' · ')}</div>
            <div>{xLabel}: {xs.fmt(tip.p.x)}</div>
            <div>{yLabel}: {ys.fmt(tip.p.y)}</div>
            {!miss(tip.p.size) && <div>{sizeLabel}: {Math.round(tip.p.size).toLocaleString()}</div>}
          </div>
        )}
      </div>
      <div className="lab-zoom-f">
        <span>{Object.entries(POS).filter(([k]) => pts.some((p) => p.pos === k)).map(([k, c]) => <span key={k} className="lab-zoom-key"><i style={{ background: c }} />{k}</span>)}<span className="lab-zoom-key"><i className="dash" />Median</span></span>
        <span className="lab-faint">{stage} · scroll or pinch to zoom, drag or arrow keys to move (Shift is faster), +/− to zoom, double-click to dive in, Esc to close</span>
      </div>
    </div>,
    document.body,
  )
}

