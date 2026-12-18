// Share images for the Lab: a branded card at the size each network wants, drawn as SVG and
// rasterised in the browser. Nothing leaves the reader's machine.

import { colorAt } from './engine.js'

const SIZES = { x: [1600, 900], ig: [1080, 1350], sq: [1080, 1080] }
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const SERIF = 'Newsreader, Georgia, serif'
const SANS = '"IBM Plex Sans", Helvetica, Arial, sans-serif'
const MONO = '"IBM Plex Mono", Menlo, monospace'

function wrap(text, max) {
  const words = String(text).split(' ')
  const lines = []
  let cur = ''
  for (const w of words) { if ((cur + ' ' + w).trim().length > max) { if (cur) lines.push(cur); cur = w } else cur = (cur + ' ' + w).trim() }
  if (cur) lines.push(cur)
  return lines
}

function tableSvg(body, x, y, w, h) {
  const cols = body.head.length
  const nameW = Math.min(360, w * 0.32)
  const rankW = 44
  const statW = (w - nameW - rankW) / Math.max(1, cols - 2)
  const rowH = Math.min(52, (h - 40) / Math.max(1, body.rows.length))
  let s = ''
  // header
  body.head.forEach((t, j) => {
    const cx = j === 0 ? x : j === 1 ? x + rankW : x + rankW + nameW + (j - 2) * statW
    const label = j > 1 && t.length > 14 ? t.slice(0, 13) + '…' : t
    s += `<text x="${j > 1 ? cx + statW / 2 : cx}" y="${y + 20}" font-family='${MONO}' font-size="15" fill="#4E535B" text-anchor="${j > 1 ? 'middle' : 'start'}" letter-spacing="1">${esc(label.toUpperCase())}</text>`
  })
  s += `<line x1="${x}" x2="${x + w}" y1="${y + 32}" y2="${y + 32}" stroke="#191B1F" stroke-width="2"/>`
  body.rows.forEach((r, i) => {
    const ry = y + 40 + i * rowH
    if (i % 2) s += `<rect x="${x}" y="${ry}" width="${w}" height="${rowH}" fill="#F6F5F2"/>`
    s += `<text x="${x + 4}" y="${ry + rowH / 2 + 6}" font-family='${MONO}' font-size="17" fill="#8B9099">${esc(r[0])}</text>`
    const nm = r[1].length > 24 ? r[1].slice(0, 23) + '…' : r[1]
    s += `<text x="${x + rankW}" y="${ry + rowH / 2 + 7}" font-family='${SANS}' font-size="21" font-weight="600" fill="#191B1F">${esc(nm)}</text>`
    r.slice(2).forEach((c, j) => {
      const cx = x + rankW + nameW + j * statW
      const bw = statW - 12
      const p = c.p
      s += `<rect x="${cx + 6}" y="${ry + 6}" width="${bw}" height="${rowH - 12}" rx="3" fill="#E9E8E4"/>`
      if (p != null) s += `<rect x="${cx + 6}" y="${ry + 6}" width="${(bw * p) / 100}" height="${rowH - 12}" rx="3" fill="${colorAt(p)}" fill-opacity=".85"/>`
      const strong = p != null && (p >= 72 || p <= 22)
      s += `<text x="${cx + statW / 2}" y="${ry + rowH / 2 + 7}" text-anchor="middle" font-family='${MONO}' font-size="19" font-weight="600" fill="${strong ? '#FFFFFF' : '#191B1F'}">${esc(c.t)}</text>`
    })
  })
  return s
}

export async function renderShare({ size, title, sub, body, foot }) {
  const [W, H] = SIZES[size] || SIZES.x
  const pad = 64
  const tl = wrap(title, size === 'x' ? 52 : 34).slice(0, 2)
  const sl = wrap(sub, size === 'x' ? 120 : 78).slice(0, 3)
  let y = pad + 14
  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`
  s += `<rect width="${W}" height="${H}" fill="#ECEBE8"/>`
  s += `<rect x="${pad / 2}" y="${pad / 2}" width="${W - pad}" height="${H - pad}" fill="#FFFFFF"/>`
  s += `<text x="${pad}" y="${y + 6}" font-family='${MONO}' font-size="16" fill="#22395A" letter-spacing="3">WCE LAB</text>`
  y += 22
  for (const l of tl) { y += 50; s += `<text x="${pad}" y="${y}" font-family='${SERIF}' font-size="48" font-weight="600" fill="#191B1F">${esc(l)}</text>` }
  s += `<rect x="${pad}" y="${y + 20}" width="120" height="4" fill="#C2A263"/>`
  y += 36
  for (const l of sl) { y += 24; s += `<text x="${pad}" y="${y}" font-family='${SANS}' font-size="18" fill="#4E535B">${esc(l)}</text>` }
  y += 24
  if (body.legend) {
    let lx = pad
    for (const [label, color] of body.legend) {
      s += `<circle cx="${lx + 7}" cy="${y + 2}" r="7" fill="${color}"/><text x="${lx + 20}" y="${y + 8}" font-family='${MONO}' font-size="16" fill="#4E535B">${esc(label)}</text>`
      lx += 40 + label.length * 10
    }
    y += 28
  }
  const bodyH = H - y - pad - 40
  if (body.kind === 'table') s += tableSvg(body, pad, y, W - 2 * pad, bodyH)
  else if (body.svg) {
    const src = body.svg
    const vb = src.getAttribute('viewBox').split(' ').map(Number)
    const sc = Math.min((W - 2 * pad) / vb[2], bodyH / vb[3])
    const inner = new XMLSerializer().serializeToString(src).replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '')
    s += `<g transform="translate(${pad + ((W - 2 * pad) - vb[2] * sc) / 2} ${y + Math.max(0, (bodyH - vb[3] * sc) / 2)}) scale(${sc})">${inner}</g>`
  }
  s += `<text x="${pad}" y="${H - pad + 6}" font-family='${MONO}' font-size="15" fill="#4E535B">${esc(foot)}</text>`
  s += `<text x="${W - pad}" y="${H - pad + 6}" text-anchor="end" font-family='${SERIF}' font-size="22" font-weight="600" fill="#22395A">WCE</text>`
  s += '</svg>'

  if (document.fonts && document.fonts.ready) await document.fonts.ready
  const img = new Image()
  const url = URL.createObjectURL(new Blob([s], { type: 'image/svg+xml;charset=utf-8' }))
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = url })
  const c = document.createElement('canvas')
  c.width = W; c.height = H
  c.getContext('2d').drawImage(img, 0, 0)
  URL.revokeObjectURL(url)
  return new Promise((res) => c.toBlob(res, 'image/png'))
}
