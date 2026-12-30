// NBA GM Savant's wide tables in a real browser (Chrome through Playwright), at 375px, 768px and 1280px: every table
// scrolls inside its own panel, its last column can be scrolled into view, the first column stays pinned while the
// rest scrolls, and the page itself never scrolls sideways. jsdom (tap.mjs) has no layout, so this is the one check
// that sees what a reader sees. On the boards, the first two number columns must be in view before any scrolling
// (Nov 25, 2026: a one-line Team column
// second from the left pushed every number off a 1280px board). The front page's board never scrolls sideways at all (2.0.0).
// Every tab of a card is opened too, and nothing in it may push the page wider than the screen.
// Data is served from public/ on disk; nothing is fetched.
//
//   GM_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tools/savant-gm/layout.mjs [public] [shots-dir]
import { chromium } from 'playwright'
import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'

const PUB = path.resolve(process.argv[2] || 'public')
const SHOTS = process.argv[3] || null
let pass = 0, fail = 0
const ok = (cond, msg) => { if (cond) { pass++; console.log('ok', msg) } else { fail++; console.log('not ok', msg) } }

const serve = async (route) => {
  const u = new URL(route.request().url())
  if (u.hostname !== 'gm.test') return route.abort()
  const rel = decodeURIComponent(u.pathname) === '/' ? '/gm-savant.html' : decodeURIComponent(u.pathname)
  let f = path.join(PUB, rel)
  if (!fs.existsSync(f) && fs.existsSync(f + '.gz')) f += '.gz'
  if (!f.startsWith(PUB) || !fs.existsSync(f)) return route.fulfill({ status: 404, body: '' })
  let body = fs.readFileSync(f)
  if (f.endsWith('.gz')) body = zlib.gunzipSync(body)
  const type = rel.endsWith('.json') ? 'application/json' : rel.endsWith('.js') ? 'text/javascript' : rel.endsWith('.css') ? 'text/css' : rel.endsWith('.html') ? 'text/html' : 'application/octet-stream'
  return route.fulfill({ status: 200, body, headers: { 'content-type': type } })
}

const browser = await chromium.launch({ executablePath: process.env.GM_CHROME || undefined })
const errors = []
// whoever runs the Clippers now: their picks show every kind of row (own, sent, swapped, taken by the league)
const clippers = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(PUB, 'gms/index.json.gz')))).boards.active.find((r) => r.team === 'LAC').file
for (const width of [375, 768, 1280]) {
  const page = await browser.newPage({ viewport: { width, height: width < 600 ? 812 : 900 } })
  page.on('pageerror', (e) => errors.push(`${width}: ${e.message}`))
  await page.route('**/*', serve)
  for (const [where, hash, sel] of [['home', '', '#homeBoard table.t'], ['leaders', '#leaders', '#skGrid .skc'], ['leaders by skill', '#leaders=drafting', '#skillBoard .lr'], ['leaders, trades', '#leaders-trades', '#callsList'], ['trade web', '#web', '#webCard'], ['trade web, a team', '#web=BOS', '#webCard'], ['trade web, a chain', '#web=BOS&chain=1', '#webCard'], ['a GM card (Jerry Krause)', '#g=krausje99x&tab=log', '#log']]) {
    await page.goto('http://gm.test/gm-savant.html' + hash)
    await page.waitForSelector(`${sel} .gl, ${sel} tr td, ${sel} .fl, ${sel} .tr`, { timeout: 15000 }).catch(() => null)
    await page.waitForTimeout(400)
    const r = await page.evaluate((sel) => {
      const doc = document.scrollingElement
      const hb = document.getElementById('homeBoard')
      const out = { pageScroll: doc.scrollWidth - window.innerWidth, tables: [], boardWidth: hb && hb.offsetParent ? hb.getBoundingClientRect().width : null }
      for (const t of document.querySelectorAll(sel)) {
        const box = t.closest('.scroll'), card = t.closest('.col')
        if (!box || !t.offsetParent) continue
        const rows = t.querySelectorAll('tr')
        const firstCell = rows[1] && rows[1].children[0]
        const nums = [...rows[0].children].filter((th) => !/^(GM|Team|Years)\b/.test(th.textContent.trim())).slice(0, 2)
        const box0 = box.getBoundingClientRect()
        const numsShown = nums.map((th) => ({ name: th.textContent.trim().replace(/\s+i$/, ''), right: Math.round(th.getBoundingClientRect().right - box0.right) }))
        const before = firstCell.getBoundingClientRect().left
        const at = box.getBoundingClientRect()
        const placed = { top: Math.round(at.top), bottom: Math.round(at.bottom), left: Math.round(at.left), width: Math.round(at.width) }
        box.scrollLeft = box.scrollWidth
        const after = firstCell.getBoundingClientRect().left
        const lastTh = rows[0].lastElementChild.getBoundingClientRect(), b = box.getBoundingClientRect(), c = card.getBoundingClientRect()
        // measured at scrollLeft 0, before the scroll below: the number columns are every column but the GM, his teams and years
        out.tables.push({
          wide: t.scrollWidth > box.clientWidth + 1,
          scrolls: box.scrollWidth > box.clientWidth + 1 ? box.scrollLeft > 0 : true,
          lastVisible: lastTh.right <= b.right + 1.5 && lastTh.left >= b.left - 1,
          insideCard: b.right <= c.right + 1 && b.left >= c.left - 1,
          pinned: Math.abs(after - before) < 1.5,
          pinnedLabel: firstCell.textContent.trim().slice(0, 30),
          numsShown,
          placed,
        })
        box.scrollLeft = 0
      }
      return out
    }, sel)
    const card = where === 'a GM card (Jerry Krause)'
    ok(r.pageScroll <= 0, `${width}px, ${where}: the page never scrolls sideways (${r.pageScroll}px)`)
    // Dec 28 2026: the light bulbs, added to every heading, made the front page's board 50px wider than its panel at 1280px
    if (where === 'home') {
      const h = await page.evaluate(() => { const b = document.getElementById('homeBoard'), t = b.querySelector('table.t')
        return { over: t ? Math.round(t.getBoundingClientRect().right - b.closest('.col').getBoundingClientRect().right) : 0, bulbs: document.querySelectorAll('wce-why[on]').length } })
      ok(h.over <= 0, `${width}px, home: the board ends inside its panel (${h.over}px past it)`)
      ok(h.bulbs > 0, `${width}px, home: the light bulbs are drawn, so these widths include them (${h.bulbs})`)
    }
    if (card && width > 640) ok(r.tables.length > 0, `${width}px, ${where}: ${r.tables.length} table(s) found`)
    if (where === 'home') {
      const b = await page.evaluate(() => {
        const rows = [...document.querySelectorAll('#homeBoard tr.link')], W = window.innerWidth
        const out = (el) => { const q = el.getBoundingClientRect(); return q.width > 0 && (q.right > W + 1 || q.left < -1) }
        return { rows: rows.length, off: rows.filter((tr) => [...tr.querySelectorAll('.gl, .track, .sc')].some(out)).length,
          thin: Math.min(...[...document.querySelectorAll('#homeBoard .track')].map((t) => t.getBoundingClientRect().height)),
          small: [...document.querySelectorAll('#teams a, .seg button, .sv-tab')].filter((x) => x.offsetParent && x.getBoundingClientRect().height < (W < 641 ? 40 : 34)).length }
      })
      ok(b.rows >= 20 && !b.off, `${width}px, home: every name, bar and score is in view without scrolling sideways (${b.rows} rows, ${b.off} cut off)`)
      ok(b.thin >= 20, `${width}px, home: the percentile bars are thick (${b.thin}px)`)
      ok(!b.small, `${width}px, home: every team, switch and tab is big enough to tap (${b.small} too small)`)
    }
    // Adam, Dec 21 2026 ("weird scrolling, not enough room for your finger"): Leaders never scrolls sideways at any width, and on a phone no
    // table does; what a phone shows is readable (12px or more) and can be tapped (40px or more)
    // the switch for how GMs are graded (Dec 29 2026): the best and worst move under each name fits in the panel at every width
    if (where === 'home') {
      const k = 'home'
      for (const how of ['at_time', 'turned_out', 'both']) {
        await page.click(`#${k}How [data-v="${how}"]`)
        const q = await page.evaluate(([k, how, sel]) => { const t = document.querySelector(sel), W = window.innerWidth, p = t.closest('.col').getBoundingClientRect(), alt = [...t.querySelectorAll('td.bw')], segs = [...document.querySelectorAll(`#${k}Seg, #${k}How, #${k}Metric`)]
          return { page: document.scrollingElement.scrollWidth - W, over: Math.round(t.getBoundingClientRect().right - p.right), alt: alt.length, seen: alt.filter((x) => x.getBoundingClientRect().height > 10 && x.getBoundingClientRect().right <= W).length,
            segs: segs.filter((x) => x.getBoundingClientRect().right > p.right + 1 || x.scrollWidth > x.clientWidth + 1).map((x) => x.id) } }, [k, how, sel])
        ok(q.page <= 0 && q.over <= 0 && !q.segs.length && q.alt > 20 && q.seen === q.alt, `${width}px, ${where}, graded ${how}: board, switches and each GM's best and worst move fit (${q.page}, ${q.over}, ${q.seen} of ${q.alt} ${q.segs})`)
      }
    }
    if (where.startsWith('leaders') || where.startsWith('trade web') || width < 641) {
      const m = await page.evaluate((sel) => {
        const box = document.querySelector(sel).closest('.col'), W = window.innerWidth, seen = (el) => { const q = el.getBoundingClientRect(); return q.width > 1 && q.height > 1 }
        const all = [...box.querySelectorAll('*')].filter(seen)
        const own = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
        return { side: all.filter((el) => /auto|scroll/.test(getComputedStyle(el).overflowX) && el.scrollWidth > el.clientWidth + 1).length,
          off: all.filter((el) => !el.closest('svg') && own(el) && (el.getBoundingClientRect().right > W + 1 || el.getBoundingClientRect().left < -1)).length,
          tiny: all.filter((el) => own(el) && !el.closest('svg, .ib, sup') && parseFloat(getComputedStyle(el).fontSize) < 12).map((el) => el.className || el.tagName).slice(0, 4),
          small: [...document.querySelectorAll('.ltabs button, .seg button, .more, .skm, .skr, .back, .zc-c button, .fold summary, #homeBlend, .rm')].filter((x) => seen(x) && x.getBoundingClientRect().height < (W < 641 ? 40 : 34)).map((x) => x.id || x.className || x.textContent) }
      }, sel)
      ok(!m.side && !m.off, `${width}px, ${where}: nothing scrolls sideways or runs off the screen (${m.side} scrollers, ${m.off} cut off)`)
      ok(!m.tiny.length, `${width}px, ${where}: all text is 12px or more (${m.tiny.join(', ') || 'none smaller'})`)
      ok(!m.small.length, `${width}px, ${where}: every switch is big enough to tap (${m.small.join(', ') || 'none small'})`)
    }
    if (card && width > 640) for (const [i, t] of r.tables.entries()) {
      const tag = `${width}px, ${where}, table ${i + 1}${t.wide ? ' (wider than its panel)' : ''}`
      ok(t.insideCard, `${tag}: its scroll panel stays inside the card`)
      ok(t.scrolls, `${tag}: scrolls sideways`)
      ok(t.lastVisible, `${tag}: the last column scrolls fully into view`)
      if (t.wide) ok(t.pinned, `${tag}: the first column stays pinned while scrolling ("${t.pinnedLabel}")`)
    }
    if (SHOTS) {
      fs.mkdirSync(SHOTS, { recursive: true })
      await page.screenshot({ path: path.join(SHOTS, `gm-${where.split(' ')[0]}-${width}.png`), fullPage: false })
      // and one with the table's own card at the top of the screen, where a phone reader meets it
      await page.evaluate((sel) => { const t = document.querySelector(sel); const c = t && (t.closest('.col') || t); if (c) window.scrollTo(0, c.getBoundingClientRect().top + window.scrollY - 8) }, sel)
      await page.waitForTimeout(150)
      await page.screenshot({ path: path.join(SHOTS, `gm-${where.split(' ')[0]}-${width}-table.png`), fullPage: false })
    }
  }
  // The round "i" and the light bulb (Adam, Dec 30 2026: "not even centered", "ugly"): drawn, in the middle of their disc, the same size,
  // in line with each other, 40px to a finger, and neither one's tap area over the other's
  for (const [where, hash] of [['home', ''], ['overview', '#g=prestsa99x'], ['trades', '#g=prestsa99x&tab=trades'], ['leaders', '#leaders']]) {
    await page.goto('about:blank')
    await page.goto('http://gm.test/gm-savant.html' + hash)
    await page.waitForSelector('.ib:visible, wce-why[on]:visible', { timeout: 15000 }).catch(() => null)
    await page.waitForTimeout(300)
    const m = await page.evaluate(() => {
      const mid = (q) => [(q.left + q.right) / 2, (q.top + q.bottom) / 2], bad = []
      let n = 0, pairs = 0
      const look = (host, btn, ink) => {
        const s = (btn.shadowRoot || host.shadowRoot || btn.querySelector('wce-i').shadowRoot).querySelector('svg'), d = s.querySelector('.disc').getBoundingClientRect(), c = mid(d), u = [...s.querySelectorAll(ink)].map((x) => { const q = x.getBoundingClientRect(); return q })
        const i = mid({ left: Math.min(...u.map((q) => q.left)), right: Math.max(...u.map((q) => q.right)), top: Math.min(...u.map((q) => q.top)), bottom: Math.max(...u.map((q) => q.bottom)) })
        if (Math.abs(i[0] - c[0]) > 0.3 || Math.abs(i[1] - c[1]) > 0.8) bad.push(`off center by ${(i[0] - c[0]).toFixed(1)}, ${(i[1] - c[1]).toFixed(1)}`)
        const a = getComputedStyle(btn, '::after'); if (parseFloat(a.width) < 40 || parseFloat(a.height) < 40) bad.push(`tap area ${a.width} by ${a.height}`)
        host.scrollIntoView({ block: 'center', behavior: 'instant' })
        const q = s.getBoundingClientRect()
        for (const x of [q.left + 1.5, (q.left + q.right) / 2, q.right - 1.5]) { const h = document.elementFromPoint(x, (q.top + q.bottom) / 2); if (!h || !(host === h || host.contains(h))) bad.push(`a tap on it lands on ${h && (h.className || h.tagName)}`) }
        return s.getBoundingClientRect()
      }
      for (const b of [...document.querySelectorAll('.ib')].filter((x) => x.checkVisibility())) {
        n++; const q = look(b, b, '.dot, .stem'), w = b.nextElementSibling
        if (w && w.matches('wce-why[on]')) { pairs++; const r = look(w, w.shadowRoot.querySelector('button'), '.ink'), q2 = b.querySelector('wce-i').shadowRoot.querySelector('svg').getBoundingClientRect(); if (Math.abs(r.width - q.width) > 0.6) bad.push(`sizes ${q.width} and ${r.width}`); if (Math.abs(r.top - q2.top) > 0.8 && r.left > q2.left) bad.push(`out of line by ${(r.top - q2.top).toFixed(1)}`) }
      }
      for (const w of [...document.querySelectorAll('wce-why[on]')].filter((x) => x.checkVisibility() && !(x.previousElementSibling && x.previousElementSibling.matches('.ib')))) { n++; look(w, w.shadowRoot.querySelector('button'), '.ink') }
      return { n, pairs, bad: [...new Set(bad)] }
    })
    ok(m.n > 0 && !m.bad.length, `${width}px, ${where}: the i and the light bulb are centered, matched and easy to tap (${m.n} icons, ${m.pairs} pairs${m.bad.length ? '; ' + m.bad.slice(0, 5).join('; ') : ''})`)
  }
  // Two front offices side by side, one season list and one pick ledger, at every width: no sideways scroll, nothing cut off, nothing small
  for (const [where, hash, sel] of [['side by side', '#compare=prestsa99x,moreyda99x', '#compare'], ['season by season', '#g=prestsa99x', '#srPanel'], ['every future pick', `#g=${clippers}&tab=roster`, '#picksPanel']]) {
    await page.goto('about:blank')
    await page.goto('http://gm.test/gm-savant.html' + hash)
    await page.waitForSelector(`${sel} .track, ${sel} .tk`, { timeout: 15000 }).catch(() => null)
    await page.waitForTimeout(250)
    if (sel === '#picksPanel') { for (const x of await page.locator('#picksPanel details>summary').all()) if (await x.isVisible()) await x.click(); await page.locator('#picks .tk:visible').first().click() }
    const m = await page.evaluate((sel) => {
      const box = document.querySelector(sel), W = window.innerWidth, seen = (el) => { const q = el.getBoundingClientRect(); return q.width > 1 && q.height > 1 }
      const all = [...box.querySelectorAll('*')].filter(seen), own = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()), size = (el) => el.getBoundingClientRect()
      return { n: box.querySelectorAll('.track, .tk').length, over: document.scrollingElement.scrollWidth - W, off: all.filter((el) => !el.closest('svg') && own(el) && (size(el).right > W + 1 || size(el).left < -1)).length,
        side: all.filter((el) => /auto|scroll/.test(getComputedStyle(el).overflowX) && el.scrollWidth > el.clientWidth + 1).length,
        tiny: all.filter((el) => own(el) && !el.closest('svg, .ib, sup') && parseFloat(getComputedStyle(el).fontSize) < 12).length,
        small: [...box.querySelectorAll('button:not(.ib), select, summary, .pd .gl')].concat(document.querySelector('.cmp') || []).filter((x) => seen(x) && size(x).height < 40).map((x) => x.className || x.tagName) }
    }, sel)
    ok(m.n > 0 && m.over <= 0 && !m.off && !m.side, `${width}px, ${where}: drawn, nothing scrolls sideways or runs off the screen (${m.n} rows or bars, ${m.over}px, ${m.off} cut off)`)
    ok(!m.tiny && !m.small.length, `${width}px, ${where}: text is 12px or more and every control 40px or more (${m.tiny} small text, ${m.small.join(', ') || 'none small'})`)
    if (sel === '#srPanel') {       // a style meant for another tab hid the seasons' names on a wide screen, and their bars shrank into that column
      const q = await page.evaluate(() => [...document.querySelectorAll('#sr .srow')].map((r) => [r.querySelector('.sy').getBoundingClientRect().width, r.querySelector('.track').getBoundingClientRect().width, r.getBoundingClientRect().width]))
      ok(q.length >= 8 && q.every(([a, b, c]) => a > 40 && b > c * 0.4), `${width}px, ${where}: every row has its season's name and a full bar`)
    }
    if (sel === '#compare') {
      await page.locator('#vsRows .vr').last().scrollIntoViewIfNeeded(); await page.mouse.wheel(0, 300); await page.waitForTimeout(150)
      const y = await page.evaluate(() => document.getElementById('vsBar').getBoundingClientRect().top)
      ok(y >= 0 && y <= 62, `${width}px, ${where}: the two names stay in view while the rows scroll (${Math.round(y)}px from the top)`)
    }
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, `gm-${where.replaceAll(' ', '-')}-${width}.png`), fullPage: true })
  }
  await page.goto('about:blank'); await page.goto('http://gm.test/gm-savant.html#tree'); await page.waitForSelector('#treeList .tdn li'); await page.waitForTimeout(250)
  const tr = await page.evaluate(() => { const c = document.querySelector('#treeList').closest('.col').getBoundingClientRect(), W = window.innerWidth, vis = (e) => e.getBoundingClientRect().width > 0
    return { over: document.scrollingElement.scrollWidth - W, past: [...document.querySelectorAll('#tree .col *')].filter((e) => vis(e) && e.getBoundingClientRect().right > c.right + 1).length, small: [...document.querySelectorAll('#tree .pchip, #tree .fmc, #treeMore')].filter((e) => vis(e) && e.getBoundingClientRect().height < 40).length } })
  ok(tr.over <= 0 && !tr.past && !tr.small, `${width}px, the executive tree: stays inside its panel, every name big enough to tap (${tr.over}px, ${tr.past} past the edge, ${tr.small} small)`)
  for (const tab of ['over', 'draft', 'trades', 'roster', 'style', 'whatif', 'log']) {
    await page.goto('about:blank')
    await page.goto(`http://gm.test/gm-savant.html#g=prestsa99x&tab=${tab}`)
    await page.waitForSelector(`#p-${tab}:not([hidden]) .col`, { timeout: 15000 }).catch(() => null)
    await page.waitForTimeout(250)
    // every fold open too: a table in a closed one ran off its card on a phone unseen (Adam, Dec 24, 2026: "the text goes a little bit off the visual")
    const q = await page.evaluate((tab) => {
      const box = document.getElementById('p-' + tab), W = window.innerWidth, at = (el) => el.getBoundingClientRect(), seen = (el) => at(el).width > 1 && at(el).height > 1
      for (const x of box.querySelectorAll('details')) x.open = true
      const own = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
      const panned = (el) => { for (let p = el.parentElement; p && p !== box; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowX)) return true; return false }
      return { over: document.scrollingElement.scrollWidth - W, open: !box.hidden, off: [...box.querySelectorAll('svg.ch')].filter((s) => at(s).right > W + 1).length,
        past: [...box.querySelectorAll('.col *')].filter((el) => seen(el) && own(el) && !el.closest('svg, .xp') && !panned(el) && (at(el).right > at(el.closest('.col')).right + 1 || at(el).left < at(el.closest('.col')).left - 1)).map((el) => el.textContent.trim().slice(0, 24)) }
    }, tab)
    ok(q.open && q.over <= 0 && !q.off, `${width}px, the ${tab} tab: opens, and nothing is wider than the screen (${q.over}px)`)
    ok(!q.past.length, `${width}px, the ${tab} tab: no text runs past the edge of its card, folds open (${q.past.slice(0, 4).join(' | ') || 'none'})`)
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, `gm-tab-${tab}-${width}.png`), fullPage: true })
  }
  await page.close()
}
// The trade web: a line says who it is when clicked, and the picture zooms in and back out without moving the page
for (const width of [375, 1280]) {
  const page = await browser.newPage({ viewport: { width, height: 900 } })
  page.on('pageerror', (e) => errors.push(`web ${width}: ${e.message}`))
  await page.route('**/*', serve)
  await page.goto('http://gm.test/gm-savant.html#web')
  await page.waitForSelector('#webCard .chain')
  await page.waitForTimeout(3500)
  const box = await page.locator('#webCanvas').boundingBox()
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
  await page.waitForTimeout(300)
  const tip = await page.locator('#webTip').innerText()
  ok(/\S+[\s\S]* to [\s\S]*, [A-Z][a-z]{2} (19|20)\d\d/.test(tip) && await page.locator('#webTip button').count() === 2, `${width}px, trade web: a clicked line names the piece, both teams and the month (${tip.split('\n')[0]})`)
  const near = () => page.evaluate(() => [document.getElementById('webBox').classList.contains('near'), window.scrollY, document.scrollingElement.scrollWidth - window.innerWidth])
  await page.locator('#webIn').scrollIntoViewIfNeeded()             // (the click below would scroll to it: only what the page does counts)
  const y = (await near())[1]
  await page.click('#webIn'); await page.waitForTimeout(900)
  const [zoomed, , wide] = await near()
  ok(zoomed && wide <= 0, `${width}px, trade web: zooms in inside its own frame`)
  await page.click('#webOut'); await page.waitForTimeout(900)
  ok(!(await near())[0] && Math.abs((await near())[1] - y) < 200, `${width}px, trade web: zooms back out to the whole picture`)
  // one tap out of a player's trades (Adam, Dec 29 2026: "now I'm kind of stuck in this Trey Murphy world")
  await page.click('#webCard .fl[data-a]'); await page.waitForTimeout(700)
  const inside = await page.evaluate(() => [location.hash.startsWith('#web&p='), !document.getElementById('webReset').hidden, document.getElementById('webReset').getBoundingClientRect().height])
  await page.click('#webReset'); await page.waitForTimeout(900)
  ok(inside[0] && inside[1] && inside[2] >= 40 && await page.evaluate(() => location.hash === '#web' && document.getElementById('webReset').hidden && !!document.querySelector('#webCard .chain')), `${width}px, trade web: following a player shows Reset, and one press goes back to the whole web`)
  let asked = false; page.on('request', (r) => { if (/headshots.*\/1628983\.png/.test(r.url())) asked = true })
  // one trade: the bar above the picture says which in full
  await page.evaluate(async () => { const D = await (await fetch('/gms/web.json')).json(), S = D.stays, a = D.assets.findIndex((x) => x[0] === 'Shai Gilgeous-Alexander'), k = S.in.findIndex((x, j) => x === a && S.team[j] === 'OKC'); location.hash = `#web&team=OKC&t=${D.trades[S.t0[k]][0].slice(3)}` }); await page.waitForTimeout(700)
  const one = await page.evaluate(() => { const b = document.querySelector('#webNow b'); return [b.scrollWidth <= b.clientWidth + 1, b.textContent] })
  ok(one[0] && /^[A-Z][a-z]{2} \d{4}$/.test(one[1]), `${width}px, trade web: one trade is named in full above the picture (${one[1]})`)
  const photo = page.waitForRequest((r) => /headshots.*\/1628983\.png/.test(r.url()), { timeout: 5000 }).then(() => true, () => false)
  await page.evaluate(() => [...document.querySelectorAll('#webCard .nd')].find((x) => x.textContent.includes('Shai Gilgeous-Alexander'))?.scrollIntoView())
  ok(asked || await photo, `${width}px, trade web: a player in what became of a trade has his photo`)
  await page.close()
}

// The charts to move around in (Dec 29 2026): dots stay in the frame, zoom in and back, a tap opens a card that fits, full screen fills it and closes
for (const width of [375, 1280]) for (const [hash, id] of [['#g=prestsa99x&tab=draft', 'dc'], ['#g=prestsa99x&tab=trades', 'ts'], ['#leaders-trades', 'cs']]) {
  const page = await browser.newPage({ viewport: { width, height: 860 } })
  page.on('pageerror', (e) => errors.push(`${id} ${width}: ${e.message}`))
  await page.route('**/*', serve)
  await page.goto('http://gm.test/gm-savant.html' + hash)
  await page.waitForSelector(`#${id} .dot`); await page.waitForTimeout(300)
  const at = () => page.evaluate((id) => { const b = document.querySelector(`#${id} .zc-b`).getBoundingClientRect(), D = [...document.querySelectorAll(`#${id} .dot`)].map((g) => g.getBoundingClientRect()), T = document.querySelector(`#${id} .zt`), t = T.getBoundingClientRect()
    return { in: D.filter((q) => q.left >= b.left - 1 && q.right <= b.right + 1 && q.top >= b.top - 1 && q.bottom <= b.bottom + 1).length, n: D.length, w: Math.max(...D.map((q) => q.width)), tip: !T.hidden && t.left >= b.left - 1 && t.right <= b.right + 1 && T.textContent.length > 15 && t.height > 60, box: [b.width, b.height], names: document.querySelectorAll(`#${id} .zn`).length, side: document.scrollingElement.scrollWidth - innerWidth } }, id)
  const a0 = await at()
  await page.locator(`#${id} [data-z="in"]`).scrollIntoViewIfNeeded()
  await page.click(`#${id} [data-z="in"]`); await page.click(`#${id} [data-z="in"]`); await page.waitForTimeout(900); const a1 = await at()
  await page.click(`#${id} [data-z="home"]`); await page.waitForTimeout(900); const a2 = await at()
  await page.evaluate((id) => document.querySelector(`#${id} .zc-b`).scrollIntoView({ block: 'center' }), id); await page.waitForTimeout(150)
  const p = await page.evaluate((id) => { const g = [...document.querySelectorAll(`#${id} .dot`)].pop().getBoundingClientRect(); return [g.x + g.width / 2, g.y + g.height / 2] }, id)
  await page.mouse.click(...p); await page.waitForTimeout(200); const a3 = await at()
  await page.click(`#${id} [data-z="full"]`); await page.waitForTimeout(300); const a4 = await at()
  await page.keyboard.press('Escape'); await page.waitForTimeout(300); const a5 = await at()
  ok(a0.in === a0.n && a0.n > 5 && a0.names >= 3 && a2.in === a0.n && a1.in < a1.n && a1.w > a0.w, `${width}px, #${id}: every dot starts in the frame, zoom goes in and Reset comes back (${a0.n} dots, ${a0.names} names, ${a1.in} left when zoomed)`)
  ok(a3.tip && a0.side <= 0 && a3.side <= 0, `${width}px, #${id}: a tap on a dot opens its card, inside the chart`)
  ok(a4.box[0] > width - 40 && a4.box[1] > 650 && Math.abs(a5.box[1] - a0.box[1]) < 2, `${width}px, #${id}: full screen fills it, Escape closes it (${a4.box.map(Math.round)})`)
  await page.close()
}

await browser.close()
ok(!errors.length, `no page errors${errors.length ? ': ' + errors.slice(0, 3).join(' | ') : ''}`)
console.log(`\n${pass} passed, ${fail} failed`)
process.exit(fail ? 1 : 0)
