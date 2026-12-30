// Share images for the Lab, in the Lab's own look: the same white page, Geist type, the same
// leaderboard (photo, name, trend line, the main stat as a bar filled to its percentile, the other
// stats as value plus percentile tag) and the same charts, at the size each network wants.
// Drawn as SVG and turned into a PNG in the reader's browser; nothing is uploaded.
//
// An SVG drawn as an image cannot use the page's fonts or load outside pictures, so the fonts and
// photos are fetched once and put inside it. A photo whose site won't hand it over keeps the plain
// silhouette (or shield) the page shows, never initials.

import { colorAt, ordinal } from './engine.js'

const SIZES = { x: [1600, 900], ig: [1080, 1350], sq: [1080, 1080] }
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const SANS = 'Geist, "IBM Plex Sans", Helvetica, Arial, sans-serif'
const MONO = '"Geist Mono", "IBM Plex Mono", Menlo, monospace'
const INK = '#09090B', MUT = '#52525B', FAINT = '#71717A', LINE = '#E4E4E7', LINE2 = '#F1F1F3', BG3 = '#F4F4F5', NAVY = '#22395A'
const FONT_CSS = 'https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@400;500;600&display=swap'

// ---- fonts and photos, fetched once a visit ----
let fontsP = null
function fonts() {
  if (fontsP) return fontsP
  fontsP = (async () => {
    const css = await (await fetch(FONT_CSS)).text()
    // latin and latin-ext only (names like Dončić); the variable font serves every weight
    const out = []
    const re = /\/\*\s*([a-z-]+)\s*\*\/\s*@font-face\s*\{([^}]*)\}/g
    let m
    while ((m = re.exec(css))) {
      if (m[1] !== 'latin' && m[1] !== 'latin-ext') continue
      const url = (m[2].match(/url\(([^)]+)\)/) || [])[1]
      const data = url && await dataUrl(url)
      if (data) out.push(`@font-face{${m[2].replace(/url\([^)]+\)/, `url(${data})`)}}`)
    }
    return out.join('\n')
  })().catch(() => '')
  return fontsP
}
// Photo sites that don't let a page read their pictures are read through the site's own address
// (vercel.json, /lab-img/...), the same picture the page shows.
const VIA = [['https://cdn.nba.com/', '/lab-img/nba/'], ['https://a.espncdn.com/', '/lab-img/espn/'], ['https://static.www.nfl.com/image/', '/lab-img/nfl/']]
const via = (url) => { for (const [a, b] of VIA) if (url.startsWith(a)) return b + url.slice(a.length); return null }
const photoCache = new Map()
function photo(url) {
  if (!url) return Promise.resolve(null)
  if (photoCache.has(url)) return photoCache.get(url)
  const p = fetchData(url).then((d) => d || (via(url) ? fetchData(via(url)) : null))
  photoCache.set(url, p)
  return p
}
function dataUrl(url) { return fetchData(url) }
function fetchData(url, ms = 6000) {
  return (async () => {
    const ctl = new AbortController()
    const t = setTimeout(() => ctl.abort(), ms)
    try {
      const r = await fetch(url, { mode: 'cors', signal: ctl.signal })
      if (!r.ok) return null
      const blob = await r.blob()
      if (!/^(image|font)\/|octet-stream/.test(blob.type)) return null
      return await new Promise((res) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = () => res(null); fr.readAsDataURL(blob) })
    } catch { return null } finally { clearTimeout(t) }
  })()
}

// a round photo with the page's grey silhouette (people) or shield (teams) behind it
let clipN = 0
function face(cx, cy, r, data, kind, ring) {
  const id = 'f' + (++clipN)
  const k = (2 * r) / 40
  const sil = kind === 'team'
    ? `<path transform="translate(${cx - r} ${cy - r}) scale(${k})" d="M20 8l10 4v8c0 6-4.4 10.4-10 12-5.6-1.6-10-6-10-12v-8z" fill="#D4D4D8"/>`
    : `<g transform="translate(${cx - r} ${cy - r}) scale(${k})"><circle cx="20" cy="15.5" r="7" fill="#D4D4D8"/><path d="M6 40c1.5-8.5 7-13 14-13s12.5 4.5 14 13z" fill="#D4D4D8"/></g>`
  let s = `<clipPath id="${id}"><circle cx="${cx}" cy="${cy}" r="${r}"/></clipPath><circle cx="${cx}" cy="${cy}" r="${r}" fill="${BG3}"/><g clip-path="url(#${id})">${sil}`
  if (data) {
    s += kind === 'team'
      ? `<image href="${data}" x="${cx - r * 0.84}" y="${cy - r * 0.84}" width="${r * 1.68}" height="${r * 1.68}" preserveAspectRatio="xMidYMid meet"/>`
      : `<image href="${data}" x="${cx - r * 1.38}" y="${cy - r + r * 0.08}" width="${r * 2.76}" height="${r * 2.02}" preserveAspectRatio="xMidYMin slice"/>`
  }
  s += '</g>'
  if (ring) s += `<circle cx="${cx}" cy="${cy}" r="${r - 1}" fill="none" stroke="${ring}" stroke-width="2.5"/>`
  return s
}

const clip = (t, n) => (t.length > n ? t.slice(0, n - 1) + '…' : t)
function wrap(text, max) {
  const lines = []
  let cur = ''
  for (const w of String(text).split(' ')) { if ((cur + ' ' + w).trim().length > max) { if (cur) lines.push(cur); cur = w } else cur = (cur + ' ' + w).trim() }
  if (cur) lines.push(cur)
  return lines
}

// ---- the leaderboard, as the page draws it ----
async function tableSvg(body, x, y, w, h, size) {
  const kind = body.faceKind
  const showSpark = body.spark && size === 'x'
  // what fits: the main stat always, then as many other columns as the width allows
  const nameW = size === 'x' ? 400 : 330
  const rankW = 46, sparkW = showSpark ? 120 : 0, mainW = size === 'x' ? 340 : 280, otherW = 150
  const room = w - rankW - nameW - sparkW - mainW
  const nOther = Math.max(0, Math.min(body.head.length - 1, Math.floor(room / otherW)))
  const otherX = x + rankW + nameW + sparkW + mainW
  const ow = nOther ? (x + w - otherX) / nOther : 0
  const headH = 40
  const rowH = Math.min(78, Math.floor((h - headH) / Math.max(1, body.rows.length)))
  const r = Math.min(24, rowH / 2 - 8)
  const photos = await Promise.all(body.rows.map((row) => photo(row.img)))
  let s = ''
  // header
  const th = (t, tx, anchor = 'start') => `<text x="${tx}" y="${y + 24}" font-family='${SANS}' font-size="16" font-weight="500" fill="${FAINT}" text-anchor="${anchor}">${esc(t)}</text>`
  s += th('#', x) + th(body.noun, x + rankW)
  if (showSpark) s += th(body.spark, x + rankW + nameW)
  s += th(clip(body.head[0], 26), x + rankW + nameW + sparkW)
  for (let j = 0; j < nOther; j++) s += th(clip(body.head[j + 1], 15), otherX + (j + 1) * ow - 8, 'end')
  s += `<line x1="${x}" x2="${x + w}" y1="${y + headH}" y2="${y + headH}" stroke="${LINE}" stroke-width="1.5"/>`
  body.rows.forEach((row, i) => {
    const ry = y + headH + i * rowH, cy = ry + rowH / 2
    if (i) s += `<line x1="${x}" x2="${x + w}" y1="${ry}" y2="${ry}" stroke="${LINE2}" stroke-width="1.5"/>`
    s += `<text x="${x}" y="${cy + 6}" font-family='${MONO}' font-size="17" fill="${FAINT}">${row.n || i + 1}</text>`
    s += face(x + rankW + r, cy, r, photos[i], kind)
    const nx = x + rankW + 2 * r + 16
    const maxCh = Math.floor((nameW - 2 * r - 26) / 12)
    s += `<text x="${nx}" y="${cy - 3}" font-family='${SANS}' font-size="22" font-weight="600" fill="${INK}" letter-spacing="-0.2">${esc(clip(row.name, maxCh))}</text>`
    if (row.sub) s += `<text x="${nx}" y="${cy + 21}" font-family='${SANS}' font-size="16" fill="${FAINT}">${esc(clip(row.sub, maxCh + 6))}</text>`
    if (showSpark && row.spark) {
      const ok = row.spark.filter((v) => v != null)
      const sx0 = x + rankW + nameW + 4, sw = sparkW - 30, sh = 34, sy0 = cy - sh / 2
      const px = (k) => (ok.length === 1 ? sx0 + sw : sx0 + (k / (ok.length - 1)) * sw)
      const py = (v) => sy0 + sh - (v / 100) * sh
      s += `<line x1="${sx0}" x2="${sx0 + sw}" y1="${py(50)}" y2="${py(50)}" stroke="${LINE}" stroke-dasharray="3 3"/>`
      if (ok.length > 1) s += `<path d="${ok.map((v, k) => (k ? 'L' : 'M') + px(k).toFixed(1) + ' ' + py(v).toFixed(1)).join(' ')}" fill="none" stroke="${MUT}" stroke-width="2"/>`
      if (ok.length) s += `<circle cx="${px(ok.length - 1)}" cy="${py(ok[ok.length - 1])}" r="4.5" fill="${colorAt(ok[ok.length - 1])}"/>`
    }
    // main stat: a bar filled to its percentile, value on the bar, the ordinal beside it
    const m = row.cells[0]
    const mx = x + rankW + nameW + sparkW, bw = mainW - 74, bh = Math.min(38, rowH - 22)
    if (m.miss) s += `<text x="${mx}" y="${cy + 6}" font-family='${MONO}' font-size="18" fill="${FAINT}">—</text>`
    else {
      const fill = m.ctx ? '#A1A1AA' : m.pc == null ? '#A1A1AA' : colorAt(m.pc)
      const fw = (bw * Math.max(m.pc == null ? 100 : m.pc, 16)) / 100
      s += `<rect x="${mx}" y="${cy - bh / 2}" width="${bw}" height="${bh}" rx="7" fill="${BG3}"/>`
      s += `<rect x="${mx}" y="${cy - bh / 2}" width="${fw}" height="${bh}" rx="7" fill="${fill}"/>`
      if (m.low) s += `<rect x="${mx}" y="${cy - bh / 2}" width="${fw}" height="${bh}" rx="7" fill="url(#hatch)"/>`
      const inBar = fw >= 22 + 11 * (m.text.length + (m.est ? 2 : 0)) // a short bar can't hold its number: it goes beside the bar, in ink
      s += `<text x="${inBar ? mx + 12 : mx + fw + 8}" y="${cy + 6.5}" font-family='${MONO}' font-size="18" font-weight="600" fill="${inBar ? '#fff' : INK}">${esc(m.text)}${m.est ? ' ◆' : ''}</text>`
      if (m.pc != null && !body.pctOnly) s += `<text x="${mx + bw + 10}" y="${cy + 6}" font-family='${MONO}' font-size="16" fill="${FAINT}">${ordinal(m.pc)}</text>`
    }
    // other stats: value and a percentile tag, outlined under the settle point
    for (let j = 0; j < nOther; j++) {
      const c = row.cells[j + 1]
      const right = otherX + (j + 1) * ow - 8
      if (!c || c.miss) { s += `<text x="${right}" y="${cy + 6}" text-anchor="end" font-family='${MONO}' font-size="18" fill="${FAINT}">—</text>`; continue }
      const tagW = c.pc == null || body.pctOnly ? 0 : 38
      if (tagW) {
        const col = c.ctx ? '#A1A1AA' : colorAt(c.pc)
        s += c.low
          ? `<rect x="${right - tagW + 1}" y="${cy - 13}" width="${tagW - 2}" height="26" rx="6" fill="#fff" stroke="${col}" stroke-width="2"/><text x="${right - tagW / 2}" y="${cy + 5.5}" text-anchor="middle" font-family='${MONO}' font-size="15" font-weight="600" fill="${c.ctx ? FAINT : col}">${c.pc}</text>`
          : `<rect x="${right - tagW}" y="${cy - 13}" width="${tagW}" height="26" rx="6" fill="${col}"/><text x="${right - tagW / 2}" y="${cy + 5.5}" text-anchor="middle" font-family='${MONO}' font-size="15" font-weight="600" fill="#fff">${c.pc}</text>`
      }
      s += `<text x="${right - tagW - (tagW ? 10 : 0)}" y="${cy + 6.5}" text-anchor="end" font-family='${MONO}' font-size="19" font-weight="500" fill="${INK}">${esc(c.text)}${c.est ? ' ◆' : ''}</text>`
    }
  })
  return s
}

// ---- a chart: the page's own drawing, with the photos the page lays over the scatter ----
async function chartSvg(src, x, y, w, h, maxRows) {
  const vb = src.getAttribute('viewBox').split(' ').map(Number)
  // a ranked list: the top rows only, at a size you can read
  const rowH = +src.getAttribute('data-rowh'), top = +src.getAttribute('data-top')
  const crop = rowH && maxRows && vb[3] > top * 2 + maxRows * rowH
  if (crop) vb[3] = top + maxRows * rowH
  const sc = Math.min(w / vb[2], h / vb[3])
  const tx = x + (w - vb[2] * sc) / 2, ty = y + Math.max(0, (h - vb[3] * sc) / 2)
  const inner = new XMLSerializer().serializeToString(src).replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '')
  let s = `<g transform="translate(${tx} ${ty}) scale(${sc})">`
  s += crop ? `<clipPath id="crop"><rect width="${vb[2]}" height="${vb[3]}"/></clipPath><g clip-path="url(#crop)">${inner}</g>` : inner
  const layer = src.parentNode && src.parentNode.querySelector('.lab-facelayer')
  if (layer) {
    const spots = [...layer.querySelectorAll('.lab-dotface')].map((el) => ({
      x: (parseFloat(el.style.left) / 100) * vb[2], y: (parseFloat(el.style.top) / 100) * vb[3],
      ring: el.style.borderColor, img: (el.querySelector('img') || {}).src || null, kind: el.classList.contains('team') ? 'team' : 'person',
    }))
    const photos = await Promise.all(spots.map((p) => photo(p.img)))
    spots.forEach((p, i) => { s += face(p.x, p.y, 15, photos[i], p.kind, p.ring) })
  }
  return s + '</g>'
}

export async function renderShare({ size, title, sub, body, foot }) {
  const [W, H] = SIZES[size] || SIZES.x
  const pad = size === 'x' ? 64 : 56
  const tl = wrap(title, size === 'x' ? 48 : 30).slice(0, 2)
  const sl = wrap(sub, size === 'x' ? 125 : 80).slice(0, 2)
  const css = await fonts()
  let y = pad
  let s = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`
  s += `<defs><style>${css}</style><pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="3.5" height="8" fill="rgba(255,255,255,.42)"/></pattern></defs>`
  s += `<rect width="${W}" height="${H}" fill="#FFFFFF"/>`
  // brand line, then the card's own title and pool line
  s += `<circle cx="${pad + 6}" cy="${y + 10}" r="6" fill="${NAVY}"/><text x="${pad + 20}" y="${y + 16}" font-family='${SANS}' font-size="18" font-weight="600" fill="${INK}">WCE Lab</text>`
  s += `<text x="${W - pad}" y="${y + 16}" text-anchor="end" font-family='${SANS}' font-size="17" fill="${FAINT}">${esc(body.product || '')}</text>`
  y += 34
  for (const l of tl) { y += 54; s += `<text x="${pad}" y="${y}" font-family='${SANS}' font-size="46" font-weight="600" fill="${INK}" letter-spacing="-1">${esc(l)}</text>` }
  y += 8
  for (const l of sl) { y += 28; s += `<text x="${pad}" y="${y}" font-family='${SANS}' font-size="19" fill="${MUT}">${esc(l)}</text>` }
  y += 22
  if (body.legend) {
    let lx = pad
    for (const [label, color] of body.legend) {
      s += `<circle cx="${lx + 7}" cy="${y + 2}" r="7" fill="${color}"/><text x="${lx + 22}" y="${y + 8}" font-family='${SANS}' font-size="17" fill="${MUT}">${esc(label)}</text>`
      lx += 44 + label.length * 9.5
    }
    y += 30
  }
  const footH = 64
  const bodyH = H - y - pad - footH + 24
  if (body.kind === 'table') s += await tableSvg(body, pad, y, W - 2 * pad, bodyH, size)
  else if (body.svg) s += await chartSvg(body.svg, pad, y, W - 2 * pad, bodyH, { x: 10, ig: 16, sq: 12 }[size])
  // footer: what it is and where it comes from
  const fy = H - pad + 6
  s += `<line x1="${pad}" x2="${W - pad}" y1="${fy - 34}" y2="${fy - 34}" stroke="${LINE}" stroke-width="1.5"/>`
  s += `<text x="${pad}" y="${fy}" font-family='${SANS}' font-size="16" fill="${FAINT}">${esc(clip(foot, size === 'x' ? 120 : 70))}</text>`
  s += `<text x="${W - pad}" y="${fy}" text-anchor="end" font-family='${SANS}' font-size="18" font-weight="600" fill="${INK}">wcehoops.com/lab</text>`
  s += '</svg>'

  const img = new Image()
  const url = URL.createObjectURL(new Blob([s], { type: 'image/svg+xml;charset=utf-8' }))
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = url })
  const c = document.createElement('canvas')
  c.width = W; c.height = H
  c.getContext('2d').drawImage(img, 0, 0, W, H)
  URL.revokeObjectURL(url)
  return new Promise((res) => c.toBlob(res, 'image/png'))
}
