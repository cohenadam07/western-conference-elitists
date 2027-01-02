// The Value tab and the per-$1M leaderboard as a reader gets them: the real basketball-savant.html and its scripts, run in
// jsdom at phone width with the published files, clicked through, and with files missing, late or held back.
//   node --test tools/savant-paid/page.mjs        (part of npm run check:savant-paid)

import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { JSDOM, VirtualConsole } from 'jsdom'

const PUB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../public')
const file = (f) => readFileSync(path.join(PUB, f), 'utf8')
// the page with its own scripts written in, so jsdom runs them in order; the site menu and outside libraries stay out
const html = file('basketball-savant.html').replace(/<script\b[^>]*\bsrc="([^"]+)"[^>]*><\/script>/g, (all, src) => {
  const f = src.replace(/\?.*/, '').replace(/^\//, '')
  return /^https?:/.test(src) || f === 'wce-nav.js' || !existsSync(path.join(PUB, f)) ? '' : `<script>${file(f).replace(/<\/script/g, '<\\/script')}</script>`
})
const wait = (ms) => new Promise((r) => setTimeout(r, ms))
const open = []
// closed as each test ends: every page holds all the seasons, and a dozen open at once ran past the 4 GB the checks allow
afterEach(() => open.splice(0).forEach((w) => w.close()))
// and in a test that opens many, each as soon as it has been checked. Let go of too, or the closed page keeps its seasons
const done = (p) => { open.splice(open.indexOf(p.w), 1); p.w.close(); for (const k in p) delete p[k] }

/* `swap(path)` may answer a request in the file's place: undefined = the file, null = not found, an Error = the network
   failed, a promise = late. */
async function visit(query, swap = () => undefined) {
  const errors = [], vc = new VirtualConsole()
  vc.on('jsdomError', (e) => { if (e.type !== 'not-implemented' && !/Not implemented/.test(e.message)) errors.push(e.message) })
  const dom = new JSDOM(html, {
    url: 'http://localhost/basketball-savant.html' + query, runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(w) {
      w.innerWidth = 375; w.innerHeight = 812
      w.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {} })
      w.scrollTo = () => {}; w.Element.prototype.scrollIntoView = () => {}
      w.IntersectionObserver = w.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} }
      // jsdom loads no scripts of its own: the guide's words are the one script the tab adds later
      const add = w.Node.prototype.appendChild
      w.Node.prototype.appendChild = function (e) {
        const r = add.call(this, e), f = e.tagName === 'SCRIPT' && e.src ? new URL(e.src).pathname.slice(1) : ''
        if (f) setTimeout(() => { if (swap(f) === undefined) { w.eval(file(f)); e.onload() } else e.onerror() })
        return r
      }
      w.fetch = async (url) => {
        const f = decodeURIComponent(new URL(url, 'http://localhost/').pathname).slice(1)
        let got = await swap(f)
        if (got instanceof Error) throw got
        if (got === undefined) got = existsSync(path.join(PUB, f)) && f ? file(f) : null
        const body = typeof got === 'string' || got === null ? got : JSON.stringify(got)
        return { ok: body !== null, status: body === null ? 404 : 200, headers: new w.Headers(), json: async () => w.JSON.parse(body), text: async () => body }
      }
    },
  })
  const w = dom.window, d = w.document
  open.push(w)
  const until = async (sel, what) => { for (let i = 0; i < 600; i++) { const e = typeof sel === 'function' ? sel() : d.querySelector(sel); if (e) return e; await wait(20) } throw new Error(`${what || sel} never came. ${errors.join('; ')}`) }
  const tap = (s) => (typeof s === 'string' ? d.querySelector(s) : s).dispatchEvent(new w.MouseEvent('click', { bubbles: true, cancelable: true }))
  const row = (k) => d.querySelector(`#pvStats .pv-row[data-k="${k}"]`)
  const pick = (s) => { const e = d.getElementById('pvSeason'); e.value = s; e.dispatchEvent(new w.Event('change', { bubbles: true })) }
  const words = (e = d.getElementById('vtab')) => e.textContent.replace(/\s+/g, ' ')
  return { w, d, errors, until, tap, row, pick, words }
}
const NOW = Object.keys(JSON.parse(file('savant-current.json')).data)[0]
const lead = (p) => p.d.querySelector('#vtab .pv-o1 .pv-lead')?.textContent || ''

test('Jokić, 2025-26: the card, every group, both pools, the search', async () => {
  const p = await visit('?p=203999&tab=value')
  await p.until('#pvStats .pv-row')
  p.pick('2025-26')
  await p.until(() => /\$55\.2M/.test(lead(p)), 'his 2025-26 pay')
  assert.match(lead(p), /^Jokić: paid \$55\.2M, played like \$\d+\.\dM( to \$\d+\.\dM)?\.$/)
  // the hand case: 1,799 points for $55.224526M is 32.6 per $1M and $31K a point
  assert.match(p.words(p.row('pts')), /Points \$31K a point\s*32\.6/)
  p.tap(p.row('pts').querySelector('.pv-rl'))
  assert.match(p.words(p.row('pts').querySelector('.pv-say')), /Points: 1,799 in 2025-26, for \$55\.2M\./)
  await p.until(() => p.w.extReady('2025-26'), 'the More stats')
  // one way to read them: his regular numbers are on his Profile, one tap away (Adam, Dec 28 2026)
  assert.ok(!p.d.querySelector('[data-pv=view]') && !/regular stats/i.test(p.words()))
  for (const pool of ['league', 'peer']) {
    p.tap(`[data-pv=pool][data-v=${pool}]`)
    for (const g of ['main', 'off', 'reb', 'def', 'val', 'ctx']) {
      p.tap(`[data-pv=group][data-v=${g}]`)
      const n = p.d.querySelectorAll('#pvStats .pv-row').length, t = p.d.getElementById('pvStats').innerHTML
      assert.ok(n >= (g === 'reb' ? 7 : 8), `${pool} ${g}: ${n} rows`)
      assert.ok(!/NaN|undefined|Infinity|\[object/.test(t), `${pool} ${g}`)
    }
  }
  // "contract adjusted numbers for every single stat available on his profile" (Adam, Dec 28 2026): every stat with a number on his Profile has a row, and a stat that can't be divided adds up
  const has = p.w.eval('METRICS').filter((m) => !m.ct && !m.pv && p.w.eval('DATA').data['2025-26'].players.find((q) => q.id === 203999).m[m.key]?.season?.v != null).map((m) => m.key), rows = new Map()
  for (const g of ['off', 'reb', 'def', 'val', 'ctx']) { p.tap(`[data-pv=group][data-v=${g}]`); for (const e of p.d.querySelectorAll('#pvStats .pv-row')) rows.set(e.dataset.k, p.words(e.querySelector('.pv-rl'))) }
  assert.ok(has.length > 180, `${has.length} stats`); assert.equal(has.filter((k) => !rows.has(k)).join(), '')
  const num = (t) => +t.replace('−', '-').replace(/[^\d.-]/g, ''); let gaps = 0
  for (const [k, t] of rows) if (!p.w.SavantPaid.counts(k)) {
    const x = t.match(/ ([^ ]+), usually ([^ ]+?)\s*(same|[+−][\d.]+(?:%|"|s| lb)?)$/); assert.ok(x, `${k}: ${t}`); gaps++
    if (!/'/.test(x[1])) assert.ok(Math.abs(num(x[1]) - num(x[2]) - (x[3] === 'same' ? 0 : num(x[3]))) < 0.0011, `${k}: ${t}`)
  }
  assert.ok(gaps > 45, `${gaps} set against his pay`)
  assert.match(p.words(p.d.getElementById('pvPoolText')), /^Paid like him: the \d+ players whose pay is closest to his, \$[\d.]+M to \$[\d.]+M in 2025-26\. Each bar is his percentile among them\./)
  const q = p.d.getElementById('pvQ'); q.value = 'deflect'; q.dispatchEvent(new p.w.Event('input', { bubbles: true }))
  assert.ok(p.row('defl') && p.d.querySelectorAll('#pvStats .pv-row').length < 4)
  await p.until('#pvPast .pv-yr'); assert.ok(p.d.querySelectorAll('#pvPast .pv-yr').length >= 11 && p.d.querySelectorAll('#pvCareer .pv-pairs .r').length === 6)
  // the season under way sits with the others, last, shaded and named, at a full season's pace: his whole salary, not the part paid so far
  const so = [...p.d.querySelectorAll('#pvCareer .pv-pairs .r')], pay26 = JSON.parse(file(`contracts/s/${NOW}.json`)).players[203999][0]
  assert.ok(so.every((r, i) => r.classList.contains('v') === (i === 5)) && new RegExp(`^${NOW}so far, \\d+ of 82 games`).test(p.words(so[5])) && p.words(so[5]).includes(`$${Math.round(pay26 / 1e6)}M`), p.words(so[5]))
  assert.deepEqual(p.errors, [])
})

test('a season he missed, a two-way player, the 1990s, and the other tabs', async () => {
  const p = await visit('?p=202681&tab=value')          // Kyrie Irving: paid $36.6M in 2025-26 and did not play
  await p.until('#vtab .pv-lead')
  assert.ok([...p.d.getElementById('pvSeason').options].some((o) => o.value === '2025-26'), 'the year he missed is in the picker')
  p.pick('2025-26')
  await p.until(() => /did not play/.test(lead(p)), 'the season he missed')
  assert.equal(p.d.getElementById('pvSeason').value, '2025-26')
  assert.ok(!p.d.querySelector('#pvStats .pv-row') && /nothing to count or rank/.test(p.words()), 'no ranks for a man who did not play')
  p.w.selectPlayer(893); p.pick('1995-96')              // Michael Jordan
  await p.until(() => /% of the cap/.test(lead(p)) && p.d.getElementById('pvSeason').value === '1995-96', 'the 1990s card')
  assert.match(p.words(), /estimate worth from 2005-06 on/)
  const sal = JSON.parse(file(`contracts/s/${NOW}.json`)).players, none = JSON.parse(file('savant-current.json')).data[NOW].players.find((x) => !sal[x.id])
  p.w.selectPlayer(none.id); p.w.setSeason(NOW)
  await p.until(() => /No salary on file/.test(lead(p)), none.name)
  p.tap('#ptabContract'); assert.ok(p.d.getElementById('vtab').hidden && !p.d.getElementById('ctab').hidden)
  p.tap('#ptabValue'); assert.ok(!p.d.getElementById('vtab').hidden && p.d.getElementById('ctab').hidden)
  p.tap('#ptabProfile'); assert.ok(p.d.getElementById('vtab').hidden && p.d.getElementById('ptabProfile').getAttribute('aria-selected') === 'true')
  assert.deepEqual(p.errors, [])
})

test('what the card says about him: rookie deals, the whole league, the address, comparing', async () => {
  const p = await visit('?p=201939&tab=value'), says = () => p.d.querySelector('#vtab .pv-o1 .pv-notes')?.textContent || ''
  const at = async (id) => { p.w.selectPlayer(id); await p.until(() => p.d.getElementById('pvStats') && p.w.location.search === `?p=${id}&tab=value` && !/Loading pay/.test(p.words()), id); return says() }
  await p.until('#pvStats .pv-row'); p.w.setSeason(NOW)
  if (NOW !== '2026-27') return      // the players below are named for that season
  // veterans whose contract file says extension or rookie scale are not on rookie deals; Wembanyama is until 2027
  for (const id of [201939, 1630578]) assert.doesNotMatch(await at(id), /rookie deal/, String(id))
  assert.match(await at(1641705), /On a rookie deal/)
  // the season under way: his past seasons are in, how much is said, and this season alone sits beside it
  await at(203999); assert.match(p.words(p.d.querySelector('.pv-crown')), /^Championship value\s*\+\d+\.\d pts\s*\d+(st|nd|rd|th) of \d+\. Put him on a contender in an average center’s place and its chance of a title goes from \d+% to about \d+%, likely between \d+% and \d+%\. Missed games lower this one\.$/)
  { const H = JSON.parse(file('contract-value/own.json'))
    if (H.teams) assert.match(p.words(p.d.querySelector('.pv-home')).replace(/The plain average of two numbers\..* none of his others\./, ''), /^Denver’s title chance this season\s*(\d+%|under 1%)\s*(Too low for one player to change much\.|What he adds is our simulation alone: (\d+%|under 1%) with him, about (\d+%|under 1%) without him the rest of the way\. That is \+\d+\.\d pts he adds, \d+(st|nd|rd|th) in the league, likely \+?\d+\.\d to \+\d+\.\d\.)/) }
  assert.match(p.words(p.d.querySelector('.pv-good')), /^How good he is\s*Points added a game, \d+(st|nd|rd|th) of \d+\s*likely \+\d+\.\d to \+\d+\.\d/)
  assert.match(p.words(p.d.querySelector('.pv-good .pv-made')), /His lineups beyond it/)
  assert.match(p.words(p.d.querySelector('.pv-o1')), /On this season alone\s*\$[\d.]+M\s*Worth counts his past seasons too, because \d+ games are too few to settle a shooting percentage\. The evidence on him is \d+% this season, \d+% last season/)
  assert.match(p.words(p.d.getElementById('pvSec_howplayer')), /The season under way.*one last season 30%, two seasons ago 12% and three ago 5%/)
  // next season's option: "if" only while it is still open (Tristan da Silva's, Tre Jones's, Towns's; the contract file decides)
  for (const id of [1641783, 1630200, 1626157]) {
    const y = JSON.parse(file(`contracts/p/${id}.json`)).years.find((x) => x.season === '2027-28' && x.salary)
    await at(id); await p.until(() => /What he must do to earn next season/.test(p.words()) || !y, 'next season ' + id)
    if (y) assert.equal(/ if (the team|he) picks up/.test(p.words()), !!y.option && !/^exercised/.test(y.option_status), y.option + ', ' + y.option_status)
  }
  // the whole league means everything on the card: the highest and lowest, and the stats that can't be divided
  await at(203999); p.tap('[data-pv=group][data-v=main]')
  const best = () => p.d.querySelector('.pv-best').textContent, a = best(); p.tap('[data-pv=pool][data-v=league]'); assert.notEqual(best(), a)
  p.tap('[data-pv=group][data-v=reb]'); const bar = () => p.row('dreb').querySelector('.pv-bar em').textContent, b = bar(); p.tap('[data-pv=pool][data-v=peer]'); assert.notEqual(bar(), b)
  assert.ok(!/-0\.0|[^\w]-\d/.test(p.words(p.d.getElementById('pvStats'))), 'true minus signs, no minus zero')
  assert.match(p.words(), /Stats marked “usually” can’t be split/)
  // BPM is points, not a percentage
  p.tap('[data-pv=group][data-v=main]'); assert.doesNotMatch(p.words(p.row('bpm').querySelector('.pv-rl')), /%/)
  p.tap('#ptabProfile'); assert.equal(p.w.location.search, '?p=203999')
  // the address stays with the card, and a leaderboard's link is only the leaderboard's
  p.w.selectPlayer(2544); assert.equal(p.w.location.search, '?p=2544')
  p.w.showLB(); await p.until('#lbTable .lb-name'); assert.equal(p.w.location.search, ''); assert.match(p.w.location.hash, /^#lb\?/)
  assert.deepEqual(p.errors, [])
})

test('a new deal: the length, what moves it, the older seasons and the board', async () => {
  const F = JSON.parse(file('contract-value/forecast.json'))
  const p = await visit('?p=203999&tab=value'), top = () => p.words(p.d.getElementById('pvDealTop'))
  await p.until('#pvStats .pv-row'); p.w.setSeason(NOW)
  if (F.wait) return assert.match(p.words(), /starts once teams have played 10 games/)
  await p.until('#pvDealTop')
  // every length in sight at once, by hand from the published file, and the sentence is about the three-year one
  const say0 = (id, n) => '$' + (F.players[id].w.slice(0, n).reduce((a, b, i) => a + b * F.caps[i], 0) / n / 1e6).toFixed(0) + 'M', lens = () => [...p.d.querySelectorAll('#pvDealTop .pv-len')].map((r) => p.words(r))
  assert.ok(top().startsWith(`About ${say0(203999, 3)} a year on a new 3-year deal.`), top())
  assert.deepEqual(lens(), [1, 2, 3, 4, 5].map((n) => `${n} year${n > 1 ? 's' : ''}${say0(203999, n)}`))
  assert.equal(p.d.querySelectorAll('#pvDeal .pv-dy').length, 5)
  assert.match(p.words(p.d.getElementById('pvDeal')), /Age\d+ now, against the same player at 27−\$/)
  assert.ok(p.d.querySelectorAll('.pv-look tbody tr').length >= 12)
  // big samples over small ones: what became of players whose short season was worse than the full one before it, as tested
  const S = F.tested.short, much = (v) => `${Math.abs(v).toFixed(1)}`
  assert.ok(p.words(p.d.getElementById('pvSec_hownew')).includes(`We checked ${S[0]} players whose short season was a point or more worse than the full one before it. The next season they were ${much(S[3])} ${S[3] < 0 ? 'below' : 'above'} average per 100. The short season had said ${much(S[1])} below, the full one ${much(S[2])} above, the forecast ${much(S[4])} ${S[4] < 0 ? 'below' : 'above'}.`), p.words(p.d.getElementById('pvSec_hownew')).slice(0, 900))
  assert.ok(S[1] < 0 && S[2] > 0)
  // one live card in 25: whole sentences and numbers, for every length
  for (const x of JSON.parse(file('savant-current.json')).data[NOW].players.filter((_, i) => i % 25 === 0)) {
    p.w.selectPlayer(x.id)
    await p.until(() => p.d.getElementById('pvDealTop') && p.w.location.search.startsWith(`?p=${x.id}&`) && !/Loading pay/.test(p.words()), x.name)
    for (const c of p.d.querySelectorAll('#pvDealTop,.pv-o0,.pv-o3')) assert.ok(!/NaN|undefined|null|Infinity|\[object|-\$/.test(p.words(c)), `${x.name}: ${p.words(c)}`)
    assert.match(top(), /^About (the minimum|\$[\d.]+[MK] a year) on a new 3-year deal\./)
    const L = lens(); assert.ok(L.length === 5 && L.every((s, i) => new RegExp(`^${i + 1} years?(minimum|\\$[\\d.]+[MK])$`).test(s)), `${x.name}: ${L.join()}`)
  }
  // a good young regular who lost most of a season: a gap no bigger than its own error is not called one
  const cur = JSON.parse(file('savant-current.json')).data[NOW].players, hurt = cur.find((x) => F.players[x.id]?.lost)
  if (hurt) {
    const [[men, a, ea], [, b, eb]] = F.lost, by = (a + b) / 2
    p.w.selectPlayer(hurt.id)
    await p.until(() => p.w.location.search.startsWith(`?p=${hurt.id}&`) && /Missing a season, at his age/.test(p.words()), hurt.name)
    assert.ok(p.words().includes(`${men} good young regulars before him lost most of a season.`), hurt.name)
    assert.equal(/they played about the minutes this forecast said, so nothing is added or taken off/.test(p.words()), Math.abs(by) <= (ea + eb) / 2)
    assert.equal(/Read the price as possibly a little (high|low)/.exec(p.words())?.[1], Math.abs(by) <= (ea + eb) / 2 ? undefined : by < 0 ? 'high' : 'low')
  }
  // a finished season is what it was: no forecast on it
  p.w.selectPlayer(203999); p.w.setSeason('2024-25')
  await p.until(() => /2024-25/.test(p.d.getElementById('pvPoolText')?.textContent || ''), 'the older season')
  assert.ok(!p.d.querySelector('.pv-o0'))
  assert.deepEqual(p.errors, [])
  // the board: best first, and nothing for a season that is over
  const l = await visit('#lb?r=deal3&c=dealnet,salary')
  const first = () => [...l.d.querySelectorAll('#lbTable tr')].slice(1).map((r) => +r.querySelectorAll('td')[2].textContent.replace(/[^\d.]/g, ''))
  await l.until('#lbTable .lb-name')
  assert.ok(first().length === 25 && first().every((x, i, a) => x > 0 && (!i || x <= a[i - 1])), first().join())
  assert.match(l.d.getElementById('lbHint').textContent, /A new deal is priced on what he should do in the seasons after this one/)
  l.w.LB.season = '2024-25'; l.w.lbRender()
  await l.until(() => /for the season under way only/.test(l.d.getElementById('lbHint').textContent), 'the older board')
  assert.deepEqual(l.errors, [])
})

test('the whole contract: what is left on it, an extension that has not started, and the best and worst lists', async () => {
  const F = JSON.parse(file('contract-value/forecast.json'))
  if (F.wait || !F.terms) return
  const m = (v) => '$' + (v / 1e6).toFixed(1) + 'M', cur = JSON.parse(file('savant-current.json')).data[NOW].players
  // somebody with an extension waiting: Poeltl for as long as his is
  const id = (F.terms[1627751]?.x ? 1627751 : +Object.keys(F.terms).find((k) => F.terms[k].x && F.players[k] && cur.some((q) => String(q.id) === k))), t = F.terms[id]
  const p = await visit(`?p=${id}&tab=value`), card = () => p.words(p.d.getElementById('pvWhole'))
  await p.until('#pvStats .pv-row'); p.w.setSeason(NOW); await p.until('#pvWhole')
  const pay = t.y.reduce((a, y) => a + y[0], 0)
  // each season is a share of its own cap, in this season's dollars; the contract's own figures stand beside it
  const cap = JSON.parse(file(`contracts/s/${NOW}.json`)).cap, now_ = (y, i) => (i ? (y[0] * cap) / F.caps[i - 1] : y[0])
  // and of this season only what his team still has to pay
  const left = 1 - p.w.SavantPaid.teamGames(cur)[cur.find((q) => String(q.id) === String(id)).team] / 82, still = (y, i) => now_(y, i) * (i ? 1 : left), today = t.y.reduce((a, y, i) => a + still(y, i), 0)
  assert.ok(left > 0 && left < 1 && card().includes(`Left to pay from today`) && card().includes(`Only the ${Math.round(100 * left)}% left of it counts`), card())
  assert.ok(card().includes(m(today)) && card().includes('The contract itself says $' + (pay / 1e6).toFixed(0) + 'M') && /to his team, \d+(st|nd|rd|th) of \d+ paid like him\s*Worth \d+% of what he is paid: about \$\d+M a season against \$\d+M\. .*That much pay usually gets \$\d+M, so he ranks \d+(st|nd|rd|th) of all \d+ contracts\./.test(card()), card())
  t.y.forEach((y, i) => assert.ok(card().includes(`Pays ${((100 * now_(y, i)) / cap).toFixed(1)}% (${m(y[0])})`), `season ${i}: ${card()}`))
  // a minus is not a player worth nothing (Adam, Dec 24 2026: "he's basically worthless?"): what he gives a season stands beside what he is paid for it
  const [, share, gives, costs] = card().match(/Worth (\d+)% of what he is paid: about \$(\d+)M a season against \$(\d+)M/), seasons = t.y.length - 1 + left
  assert.ok(Math.abs(costs - today / seasons / 1e6) <= 0.51 && Math.abs(gives - (share / 100) * costs) <= 1, `${gives} and ${costs} a season over ${seasons}`)
  assert.equal(p.d.querySelectorAll('#pvWhole .pv-dy').length, t.y.length)
  assert.equal(p.d.querySelectorAll('#pvWhole .pv-parts li').length, 2); assert.equal(p.d.querySelectorAll('#pvWhole .t').length, 1)
  assert.match(card(), /His extension, not started yet/); assert.ok(card().includes(`pays ${m(t.y.reduce((a, y, i) => a + (i >= t.x ? now_(y, i) : 0), 0))}`) && card().includes(`pays ${m(t.y.reduce((a, y, i) => a + (i < t.x ? still(y, i) : 0), 0))}`), card())
  assert.ok(!/NaN|undefined|null|Infinity|\[object/.test(card()), card())
  // one label opens the tab, with the two numbers behind it (Adam, Dec 27 2026), and they are the ones the card below gives
  const first_ = p.d.querySelector('#vtab .pv-card'), top = p.words(first_) + ' ' + p.words(p.d.getElementById('pvSec_call'))
  assert.ok(first_.classList.contains('pv-call') && Object.values(p.w.SavantPaid.CALLED).includes(first_.querySelector('.pv-cl').textContent), top)
  const said = top.match(/orth about \$(\d+)M a season through ([\d-]+), paid \$(\d+)M\. Ranks \d+(?:st|nd|rd|th) of \d+ contracts/)
  assert.ok(said && said[1] === gives && said[3] === costs && said[2] === t.y.length + 2025 + '-' + String((t.y.length + 2026) % 100).padStart(2, '0'), top)
  assert.ok(first_.querySelectorAll('.pv-cs i').length === 7 && first_.querySelectorAll('.pv-cs .on').length === 1 && !/NaN|undefined|null/.test(top), top)
  // the page's first card, above this season and the new deal
  assert.ok(p.d.querySelector('#vtab .pv-o0').contains(p.d.getElementById('pvWhole')))
  // the list. This season by itself first, rookies by the same rule as everyone; then every season left together. Five from each end, and him where he stands
  const list = () => [...p.d.querySelectorAll('#pvList .pv-peer')], dollars = (x) => +x.replace(/[^\d.]/g, '') * (/K/.test(x) ? 0.001 : 1) * (/−/.test(x) ? -1 : 1), worth = (b) => dollars(b.querySelector('.m b').textContent), usual = (b) => dollars(b.querySelector('.m').innerHTML.split('usually ')[1])
  const rank = (b) => +b.querySelector('.k').textContent, said_ = () => p.words(p.d.querySelector('#pvList .pv-say1')), how = p.words(p.d.getElementById('pvSec_list'))
  assert.match(how, /this season alone.*Nothing from later years is in it\. Rookies are priced like everyone else/)
  const nets = { 0: p.w.SavantPaid.oneSeason, all: p.w.SavantPaid.wholeDeals }
  for (const k of ['0', 'all']) {
    if (k === 'all') p.tap('[data-pv=yr][data-v=all]')
    assert.equal(p.d.querySelector(`[data-pv=yr][data-v="${k}"]`).getAttribute('aria-pressed'), 'true')
    const rows = list(), me = rows.filter((b) => b.classList.contains('me')), over = rows.map((b) => worth(b) - usual(b)), r = rows.map(rank), n = +(said_().match(/ of (\d+)\./) || how.match(k === 'all' ? /as good a season\. (\d+) contracts/ : /(\d+) contracts\./))[1]
    assert.ok(typeof nets[k] === 'function' && me.length === 1 && rows.length <= 11 && rows.length >= 10, `${k}: ${rows.length}`)
    assert.ok((k === 'all' || over.every((x, i) => !i || x <= over[i - 1] + 2.1)) && over.slice(0, 5).every((x) => x > 0) && over.slice(-5).every((x) => x < 0), `${k}: ${over.join()}`)
    assert.deepEqual([...r.slice(0, 5), ...r.slice(-5)], [1, 2, 3, 4, 5, n - 4, n - 3, n - 2, n - 1, n]); assert.ok(r.every((x, i) => !i || x > r[i - 1]), r.join())
    // the sentence says what his row says
    assert.ok(new RegExp(` is ${rank(me[0])}(st|nd|rd|th) of ${n}\\.`).test(said_()) && said_().includes(`worth ${me[0].querySelector('.m b').textContent.slice(6)}`) && said_().endsWith(`usually gets ${me[0].querySelector('.m').innerHTML.split('usually ')[1]}.`), said_())
    // by hand from the files, this season: his salary, and what is written beside it adds up. The page rounds to a million
    if (k === '0') rows.forEach((b) => { const [, c] = b.querySelector('small').textContent.match(/^paid (\$[\d.]+[MK]?)/), own = JSON.parse(file(`contracts/s/${NOW}.json`)).players[b.dataset.go][0]
      assert.ok(Math.abs(dollars(c) - own / 1e6) <= 0.51, b.textContent) })
    assert.ok(rows.every((b) => /^paid \$/.test(b.querySelector('small').textContent) && /^worth −?\$[\d.]+[MK]?usually \$[\d.]+[MK]?$/.test(b.querySelector('.m').textContent)), 'every contract in the list says what it pays, what it is worth and what that pay usually gets')
  }
  const go = list().find((b) => !b.disabled && !b.classList.contains('me')).dataset.go; p.tap(`#pvList [data-go="${go}"]`)
  await p.until(() => p.w.location.search.startsWith(`?p=${go}&`), 'the player tapped')
  assert.deepEqual(p.errors, [])
  // the leaderboard, worst first from its address
  const l = await visit('#lb?r=dealnet&c=moneyleft,dealworth&o=rev'), col = () => [...l.d.querySelectorAll('#lbTable tr')].slice(1).map((r) => dollars(r.querySelectorAll('td')[2].textContent))
  await l.until('#lbTable .lb-name')
  assert.ok(col().length === 25 && col().every((x, i, a) => x < 0 && (!i || x >= a[i - 1])), col().join())
  assert.match(l.d.getElementById('lbHint').textContent, /everything left on it from today, the rest of this season included/)
  assert.deepEqual(l.errors, [])
})

test('the leaderboard turned around keeps low samples last, and per $1M marks none on a stat it divides', async () => {
  // corner three-point percentage on finished-season rows, so nothing is still settling: main's low-sample rule (B518) beside our turn-around
  const m = await visit(`?p=1628369&tab=value`); await m.until('#pvStats .pv-row')
  const div = [...file('basketball-savant.html').matchAll(/"key": "([^"]+)"/g)].map((x) => x[1]).find((k) => m.w.svPaid.counts(k) && (m.w.byKey(k) || {}).thr > 0)
  assert.ok(div, 'a stat that is divided by pay and has a sample line')
  const read = async (o) => { const l = await visit(`#lb?s=2025-26&r=c3pct&n=1000&c=${div}${o}`); await l.until('#lbTable .lb-name')
    const rows = [...l.d.querySelectorAll('#lbTable tr')].slice(1).map((r) => { const c = r.querySelectorAll('td')[2]; return { v: parseFloat(c.textContent), low: !!c.querySelector('.lb-low'), next: !!r.querySelectorAll('td')[3].querySelector('.lb-low') } })
    assert.deepEqual(l.errors, []); return rows }
  for (const [o, sign] of [['', -1], ['&o=rev', 1]]) {
    const rows = await read(o), first = rows.findIndex((r) => r.low)
    assert.ok(first > 0 && rows.slice(first).every((r) => r.low), `every low sample after everyone over the line${o}`)
    for (const part of [rows.slice(0, first), rows.slice(first)]) assert.ok(part.every((r, i) => !i || sign * (r.v - part[i - 1].v) >= -0.11), `in order${o}`)
  }
  assert.ok((await read('')).some((r) => r.next) && (await read('&d=per')).every((r) => !r.next), `${div} per $1M carries no low-sample star`)
})

test('injuries ignored: the switch, every number it changes, and back again', async () => {
  const F = JSON.parse(file('contract-value/forecast.json'))
  if (F.wait || !F.terms || !F.well) return
  // Jalen Williams, who it was asked about, for as long as he has seasons left; then whoever has the most minutes to get back
  const cur = JSON.parse(file('savant-current.json')).data[NOW].players.map((q) => String(q.id)), gap = (k) => F.players[k].well.w[0] - F.players[k].w[0]
  const id = F.terms[1631114]?.y.length > 1 && F.players[1631114] ? '1631114' : Object.keys(F.players).filter((k) => F.terms[k]?.y.length > 2 && cur.includes(k)).sort((a, b) => gap(b) - gap(a))[0]
  const p = await visit(`?p=${id}&tab=value`), text = (q) => p.words(typeof q === 'string' ? p.d.querySelector(q) : q), all = () => text('#vtab')
  await p.until('#pvStats .pv-row'); p.w.setSeason(NOW); await p.until('#pvInj')
  const ignored = () => p.d.querySelector('#pvInj [role=switch]').getAttribute('aria-checked') === 'true'
  assert.ok(!ignored() && !/Injuries ignored\./.test(text('#pvWhole')), 'counted until he says otherwise')
  assert.match(all(), /One season of his contract\. Over all \d+ seasons left he is [+−]\$/)
  // a likely range on every season after this one, and none on this one
  const rows = () => [...p.d.querySelectorAll('#pvWhole .pv-dy')]
  assert.ok(rows().slice(1).every((r) => r.querySelector('em') && /likely \d+ to \d+%/.test(text(r))) && !rows()[0].querySelector('em'), text('#pvWhole'))
  const was = p.d.getElementById('pvWhole').innerHTML, net = () => text('#pvWhole .pv-net b'), before = net(), list = text('#pvList'), deal = text('#pvDealTop'), good = text('.pv-good')
  p.tap('#pvInj [role=switch]'); await p.until('#pvInj.off')
  assert.ok(ignored() && /injuries ignored/.test(text('.pv-call')), 'the switch is on, and the label at the top says so')
  assert.ok(text('#pvWhole').includes(`Injuries ignored. With them counted: ${before}`) && net() !== before, text('#pvWhole'))
  assert.match(all(), /worth \$[\d.]+M if nobody had been hurt/); assert.match(text('#pvSec_inj'), /What if nobody had been hurt\?.*for him\. How good he is when he plays stays the same/)
  assert.ok(text('#pvList') !== list && /Injuries ignored/.test(text('#pvSec_list')) && text('#pvDealTop') !== deal && /Injuries ignored/.test(text('#pvDealTop')))
  assert.equal(text('.pv-good'), good, 'how good he is does not move')
  assert.ok(!/NaN|undefined|null|Infinity|\[object/.test(all()), all())
  p.tap('#pvInj [role=switch]'); await p.until(() => !p.d.querySelector('#pvInj.off'), 'back')
  assert.equal(p.d.getElementById('pvWhole').innerHTML, was)
  // a finished season has no switch: what was missed then was missed
  p.w.setSeason(p.w.DATA?.seasons?.[1] || '2025-26'); await p.until(() => !p.d.getElementById('pvWhole'), 'last season'); assert.equal(p.d.getElementById('pvInj'), null)
  assert.deepEqual(p.errors, [])
})

test('four tabs for someone who knows nothing: few words, one picture a question, and every picture says what the numbers say', async () => {
  // Adam, Dec 27 2026: "It is too many words without having expanded for them", then "Approach it like a user who knows nothing."
  const cur = JSON.parse(file('savant-current.json')).data[NOW].players, some = cur.filter((_, i) => i % 40 === 0).map((x) => x.id)
  const p = await visit('?p=1628369&tab=value'), F = JSON.parse(file('contract-value/forecast.json'))
  const one = (q) => p.d.querySelector(q), many = (q, e = p.d) => [...e.querySelectorAll(q)]
  await p.until('#pvStats .pv-row'); p.w.setSeason(NOW)
  if (F.wait || !F.terms) return
  // what is on the screen: everything but the other tabs and what a closed line holds
  const seen = () => {
    const c = p.d.getElementById('vtab').cloneNode(true)
    many('details:not([open])', c).forEach((d) => [...d.children].forEach((x) => { if (x.tagName !== 'SUMMARY') x.remove() }))
    many('[hidden]', c).forEach((x) => x.remove())
    return many('*', c).flatMap((e) => [...e.childNodes].filter((x) => x.nodeType === 3).map((x) => x.textContent)).join(' ').trim().split(/\s+/).length
  }
  const M = (x) => +x.replace(/[^\d.]/g, '') * (/K/.test(x) ? 1e3 : /B/.test(x) ? 1e9 : /M/.test(x) ? 1e6 : 1)
  const cap = JSON.parse(file(`contracts/s/${NOW}.json`)).cap, shown = { deal: 0, squares: 0, price: 0 }
  for (const id of [1628369, ...some]) {
    p.w.selectPlayer(id)
    await p.until(() => (p.w.location.search.startsWith(`?p=${id}&`) && p.d.getElementById('pvStats') && !/Loading pay/.test(p.words())) || /No salary on file/.test(p.words()), id)
    if (/No salary on file/.test(p.words())) continue
    await p.until(() => !one('#pvCareer') || !/Working out/.test(one('#pvCareer').textContent), 'his other seasons')
    for (const k of one('[data-vt]') ? ['deal', 'player', 'stats', 'league'] : []) {
      p.tap(`[data-vt=${k}]`)
      assert.deepEqual(many('#vtab [role=tabpanel]').filter((e) => !e.hidden).map((e) => e.id), ['pvPane_' + k])
      assert.equal(one('[data-vt][aria-selected=true]').dataset.vt, k)
      assert.ok(seen() < 260, `${id} ${k}: ${seen()} words before a tap`)
      // one line opens on a tab, closed to start with, and nothing inside it opens again but a stat's own explainer (Adam, Dec 28 2026: "there's too many drop downs")
      const lines = many(`#pvPane_${k} details`)
      assert.ok(lines.length <= 1 && lines.every((e) => !e.querySelector('details') && (!e.open || k === 'stats' && !one('.pv-pr'))), `${id} ${k}: ${lines.length} lines that open`)
      assert.equal(many('#vtab details').length, many('#vtab [role=tabpanel] details').length, 'none outside the tabs')
      assert.ok(many(`#pvPane_${k} select, #pvPane_${k} [aria-expanded]:not(.pv-rl)`).length === 0, 'and no menu')
      // and no more than one choice to make in sight: injuries on the first, this season or all of them on the last
      const picks = many(`#pvPane_${k} [data-pv]`).filter((e) => !e.closest('details')).map((e) => e.dataset.pv); assert.ok(new Set(picks).size <= 1 && picks.length <= 2, `${id} ${k}: ${picks.join()}`)
    }
    // the sentence over the bars says what the bars show: which seasons he is worth more in, by 3% of the cap or more
    const rows = many('#pvAsk_deal .pv-pairs .r').map((r) => { const [a, b] = many('p b', r).map((x) => M(x.textContent)); return b - a }), say = one('#pvAsk_deal .pv-say1')?.textContent || ''
    if (rows.length && /^(Worth|Paid) /.test(say) && rows.every((g) => Math.abs(Math.abs(g) - 0.03 * cap) > 1.1e6)) {
      shown.deal++
      const up = rows.filter((g) => g > 0.03 * cap).length, down = rows.filter((g) => g < -0.03 * cap).length
      assert.equal(/Worth more than/.test(say), up > 0, `${id}: ${say}`); assert.equal(/Paid more than/.test(say), down > 0, `${id}: ${say}`)
      assert.equal(/every season left/.test(say), rows.length > 1 && [up, down, rows.length - up - down].includes(rows.length), `${id}: ${say}`)
    }
    // the total under the bars is the contract's own
    const sum = one('#pvAsk_deal .pv-sum b')?.textContent, net = one('#pvWhole .pv-net b')?.textContent
    if (sum && sum !== 'Even') assert.ok(M(sum) === M(net) && /behind/.test(sum) === /−/.test(net), `${id}: ${sum}, ${net}`)
    // a hundred squares, coloured as the sentence and the exact numbers say
    if (one('.pv-waf')) {
      shown.squares++
      const n = (c) => many('.pv-waf i' + c).length, line = one('#pvAsk_title .pv-say1').textContent
      const [, withHim, without] = line.match(/about (\d+) times in 100\. With an average [a-z]+ instead, (\d+)\./).map(Number)
      assert.equal(n(''), 100); assert.equal(n('.a') + n('.b'), withHim); assert.equal(n('.a') + n('.c'), without)
      const said = p.words(one('.pv-crown')).match(/from (\d+)% to about (\d+)%/); if (said) assert.deepEqual([+said[1], +said[2]], [without, withHim], String(id))
    }
    if (one('.pv-hist')) assert.equal(many('.pv-hist i.me').length, 1)
    if (one('.pv-pr')) shown.price++
    assert.ok(!/NaN|undefined|null|Infinity|\[object/.test(p.words()), String(id))
  }
  assert.ok(shown.deal > 3 && shown.squares > 3 && shown.price > 3, JSON.stringify(shown))
  // the arrow keys move between tabs, round the end; the tab stays put on the next player, as does a line he opened
  const key = (from, k) => one(`[data-vt=${from}]`).dispatchEvent(new p.w.KeyboardEvent('keydown', { key: k, bubbles: true }))
  p.w.selectPlayer(1628369); await p.until(() => p.w.location.search.startsWith('?p=1628369&') && one('#pvMore_player'), 'back')
  p.tap('[data-vt=deal]'); key('deal', 'ArrowLeft'); assert.ok(!one('#pvPane_league').hidden && one('#pvPane_deal').hidden)
  key('league', 'ArrowRight'); assert.ok(!one('#pvPane_deal').hidden)
    p.tap('[data-vt=player]'); p.tap('#pvMore_player > summary')
  await p.until(() => one('#pvMore_player').open, 'opened'); await wait(60)
  p.w.selectPlayer(203999); await p.until(() => p.w.location.search.startsWith('?p=203999&') && one('#pvMore_player'), 'the next player')
  assert.ok(one('#pvMore_player').open && !one('#pvPane_player').hidden)
  // a point's price by hand, from the published files: pay so far over points so far, his own and the middle one of the men paid closest to him
  const pays = JSON.parse(file(`contracts/s/${NOW}.json`)).players, played = p.w.SavantPaid.teamGames(cur), closest = p.words(one('#pvAsk_stats')).match(/middle of the (\d+) players paid closest to him, \$(\d+)M to \$(\d+)M/)
  const each = (x) => { const q = x.m.pts?.season, pts = q?.v * q?.n / 75; return pts ? (pays[x.id][0] * played[x.team]) / 82 / pts : Infinity }
  const near = cur.filter((x) => x.id !== 203999 && pays[x.id] && x.m.pts?.season?.n && pays[x.id][0] >= (+closest[2] - 0.5) * 1e6 && pays[x.id][0] <= (+closest[3] + 0.5) * 1e6).map(each).sort((a, b) => a - b)
  assert.ok(Math.abs(near.length - closest[1]) <= 4, `${near.length} by hand, ${closest[1]} on the page`)
  const [, his, usual] = p.words(one('.pv-pr .r')).match(/^A point\s*\$([\d.,]+[MK]?)usually \$([\d.,]+[MK]?)/)
  assert.ok(Math.abs(M(his) / each(cur.find((x) => x.id === 203999)) - 1) < 0.03, his)
  assert.ok(M(usual) >= near[Math.floor(near.length / 2) - 3] * 0.98 && M(usual) <= near[Math.floor(near.length / 2) + 3] * 1.02, `${usual} usually, ${near[Math.floor(near.length / 2)]} by hand`)
  assert.deepEqual(p.errors, [])
})

test('the label stays put, the math has an index, and the words that need it say what they mean', async () => {
  // Adam, Dec 29 2026, on the preview: no gold bar over the label, the label across the top "no matter what you click", "a little index at the top",
  // "Level of pay? His level of impact?", "What does paid like him mean? Maybe if you hover, it should say"
  const p = await visit('?p=1628369&tab=value'), one = (q) => p.d.querySelector(q), many = (q, e = p.d) => [...e.querySelectorAll(q)]
  await p.until('#pvStats .pv-row'); await p.until(() => one('#pvPast .pv-yr') && one('#pvSec_need'), 'the parts that load last')
  const stick = one('.pv-stick'), css = html.match(/\.pv-stick\{[^}]*\}/)[0]
  assert.deepEqual([/position:sticky/.test(css), stick.contains(one('.pv-call')), stick.contains(one('.pv-tabs')), !!one('.pv-pane .pv-call')], [true, true, true, false], 'the label and the tabs stick together, outside every tab')
  assert.doesNotMatch(html, /\.(pv-call|pv-stick|ct-top)\{[^}]*border-top:[^;}]*gold/, 'no gold bar on top of the first card')
  for (const k of ['deal', 'player', 'stats', 'league']) { p.tap(`[data-vt=${k}]`); assert.ok(one('.pv-call') && !one('.pv-call').closest('[hidden]'), k) }
  // every part of an opened line is in its index, in order, and the index goes there
  for (const k of ['deal', 'player', 'league']) {
    p.tap(`[data-vt=${k}]`); p.tap(`#pvMore_${k} > summary`); await p.until(() => one('#pvMore_' + k).open, k + ' opened')
    const d = one('#pvMore_' + k), parts = many('.pv-part', d).map((e) => e.id), ix = many('[data-ix]', d)
    assert.ok(parts.length > 2 && !d.querySelector('.pv-ix').hidden, k); assert.deepEqual(ix.map((b) => b.dataset.ix), parts, k)
    for (const b of ix) assert.equal(b.textContent, p.d.getElementById(b.dataset.ix).querySelector('h3 span').textContent)
    p.tap(ix.at(-1)); assert.ok(p.d.getElementById(parts.at(-1)).contains(p.d.activeElement), 'the reader lands on the part')
    p.tap(p.d.getElementById(parts.at(-1)).querySelector('[data-up]')); assert.ok(d.querySelector('.pv-ix').contains(p.d.activeElement), 'and can go back')
    const n = p.words(d).split(' ').length; assert.ok(n < 2300, `${k}: ${n} words behind the line`)
    assert.ok(many('.pv-tp p', d).every((e) => e.textContent.split(/\s+/).length <= 75), k + ': no long paragraph')
  }
  assert.match(p.words(one('#pvAsk_good')), /Players with about the same impact\s*Impact is the points a game each one adds\. Pay isn’t in it\./)
  // who "paid like him" is: on a hover, and in the line under the choice for a finger
  const b = one('[data-pv=pool][data-v=peer]'), far = one('[data-pv=pool][data-v=league]'), over = (e, t) => e.dispatchEvent(Object.assign(new p.w.MouseEvent(t, { bubbles: true }), { pointerType: 'mouse' }))
  over(b, 'pointerover'); assert.match(one('#pvTip').textContent, /^Against the \d+ players whose pay is closest to his, \$[\d.]+M to \$[\d.]+M in /); assert.ok(!one('#pvTip').hidden && b.getAttribute('aria-describedby') === 'pvTip')
  over(far, 'pointerover'); assert.match(one('#pvTip').textContent, /^Against all \d+ players on a full salary/)
  p.d.dispatchEvent(new p.w.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); assert.ok(one('#pvTip').hidden && !far.hasAttribute('aria-describedby'), 'Escape puts it away')
  p.tap(far); assert.match(p.words(one('#pvPoolText')), /^Whole league: all \d+ players on a full salary/)
  const w = one('.pv-term'); p.tap(w); assert.ok(!one('#pvTip').hidden && w.getAttribute('aria-expanded') === 'true' && /cost a team trying to win a title/.test(one('#pvTip').textContent), 'a tap says it too')
  assert.deepEqual(p.errors, [])
})

test('files missing, late or held back: nothing false is shown', async () => {
  // the More stats fail to load: the drive stats that live there are absent, not zero
  const a = await visit('?p=2544&tab=value', (f) => (/^savant-ext\/s\//.test(f) ? new Error('offline') : undefined))
  await a.until('#pvStats .pv-row')
  a.tap('[data-pv=group][data-v=off]')
  await a.until(() => a.w.extKnown(NOW), 'the failed file')
  assert.ok(a.row('pts') && !a.row('drvpts') && !a.row('drvft') && !a.row('wo3p'))
  // salaries fail, then come back on the next visit to the tab
  let down = true
  const b = await visit('?p=2544&tab=value', (f) => (down && /^contracts\/s\//.test(f) ? new Error('offline') : undefined))
  await b.until(() => /Pay could not be loaded/.test(b.words()), 'the failure')
  down = false; b.tap('#ptabProfile'); b.tap('#ptabValue')
  await b.until('#pvStats .pv-row')
  // the nightly gate holds the season back: no number anywhere, the reason said, on the card and on the leaderboard
  const held = { ...JSON.parse(file('contract-value/model.json')), hold: { season: NOW, why: 'test' } }
  const c = await visit('?p=2544&tab=value', (f) => (f === 'contract-value/model.json' ? held : undefined))
  await c.until(() => /Held back for now/.test(lead(c)), 'the hold')
  assert.ok(!c.d.querySelector('#pvStats') && !/\$\d/.test(c.words()))
  const l = await visit('#lb?r=yearnet&c=worthfull', (f) => (f === 'contract-value/model.json' ? held : undefined))
  await l.until(() => /held back until they pass/.test(l.d.getElementById('lbTable').textContent), 'the hold on the board')
  for (const x of [a, b, c, l]) done(x)
  // the new-deal forecast held back, not started, or not there: the rest of the tab stands
  for (const [f, says] of [[{ season: NOW, hold: 'test' }, /failed a check overnight/], [{ season: NOW, wait: 'fewer than 10 games' }, /starts once teams have played 10 games/], [null, null], [new Error('offline'), null]]) {
    const n = await visit('?p=2544&tab=value', (x) => (x === 'contract-value/forecast.json' ? f : undefined))
    await n.until('#pvStats .pv-row')
    const next = n.d.getElementById('pvAsk_next'); assert.ok(!n.d.querySelector('.pv-o0'))
    if (says) assert.match(n.words(next), says); else assert.ok(!next)
    assert.ok(!n.d.getElementById('pvDealTop') && /paid \$/.test(n.words()))
    assert.deepEqual(n.errors, []); done(n)
  }
  // each team's title chance held back, not started, or not there: the line says so or is gone, and championship value stands
  const own = JSON.parse(file('contract-value/own.json')), card = JSON.parse(file('savant-current.json')).data[NOW].players.find((p) => p.id === 2544)
  for (const [f, says] of [...(own.teams ? [[{ ...own, new: { 2544: card.team } }, /’s title chance doesn’t count him yet\. It does from his second game there\./]] : []), [{ season: NOW, hold: 'test' }, /title chance failed a check overnight/], [{ season: NOW, wait: 'fewer than 10 games' }, null], [new Error('offline'), null]]) {
    const n = await visit('?p=2544&tab=value', (x) => (x === 'contract-value/own.json' ? f : undefined))
    await n.until('#pvStats .pv-row')
    assert.ok(!n.d.querySelector('.pv-home') && n.d.querySelector('.pv-crown')); if (says) assert.match(n.words(n.d.querySelector('.pv-title')), says)
    assert.deepEqual(n.errors, []); done(n)
  }
  // his team's title chance: halfway between ours and the betting markets', both under it, with the date and source; with an old board or none, ours alone. What he adds never moves
  { const H = JSON.parse(file('contract-value/own.json')), day = (back) => new Date(Date.now() - back * 864e5).toISOString().slice(0, 10)
    const team = H.teams && Object.entries(H.teams).sort((a, b) => b[1].odds - a[1].odds)[0][0], id = team && H.teams[team].first.id
    const board = (back) => ({ season: NOW, day: day(back), source: 'The Odds API', url: 'https://the-odds-api.com/', books: ['DraftKings', 'FanDuel'], teams: { [team]: 0.253 } })
    const adds = []
    for (const [f, shown] of team ? [[board(0), 1], [board(4), 0], [new Error('offline'), 0]] : []) {
      const n = await visit(`?p=${id}&tab=value`, (x) => (x === 'contract-value/market.json' ? f : undefined))
      await n.until('#pvStats .pv-row')
      const ours = H.teams[team].odds, pct = (v) => `${Math.round(100 * v)}%`, bar = n.d.querySelector('#pvAsk_title .pv-mkt'), top = n.words(n.d.getElementById('pvOdds')), home = n.words(n.d.querySelector('.pv-home'))
      assert.equal(!!bar, !!shown, JSON.stringify(f)); assert.equal(/Betting markets/.test(home), !!shown)
      assert.equal(top, shown ? `${pct((ours + 0.253) / 2)}halfway between these two` : `${pct(ours)}from our simulation of the season`)
      assert.ok(home.includes(`this season${pct(shown ? (ours + 0.253) / 2 : ours)}`) && home.includes(`What he adds is our simulation alone: ${pct(ours)} with him`), home)
      if (shown) { assert.match(n.words(bar), /^Betting markets, [A-Z][a-z]{2} \d+25%$/); assert.match(n.words(bar.previousElementSibling), new RegExp(`^Our simulation${pct(ours)}$`)); assert.match(home, /The plain average of two numbers\. Our simulation: \d+%\. Betting markets: 25%, the middle of DraftKings, FanDuel on [A-Z][a-z]{2} \d+, with the bookmakers’ cut taken out, from The Odds API\. The markets are in this one number only/) }
      // each bar fills to its own percentage of a 0 to 100 track: 43% once filled all of it, drawn against the bigger of the two (Jan 1 2027)
      if (shown) for (const [b, v] of [[bar.previousElementSibling, ours], [bar, 0.253]]) assert.ok(Math.abs(parseFloat(b.querySelector('.pv-t i').style.width) - 100 * v) < 0.01, `${n.words(b)} drawn at ${b.querySelector('.pv-t i').style.width}`)
      adds.push(home.match(/That is .+? he adds/)[0])
      assert.deepEqual(n.errors, []); done(n)
    }
    assert.equal(new Set(adds).size, team ? 1 : 0) }
  // Savant value fails to load: the pay stands, and the page says what is missing
  const e = await visit('?p=2544&tab=value', (f) => (f === 'savant-value.json' ? null : undefined))
  await e.until('#vtab .pv-lead')
  assert.match(e.words(), /What his play was worth could not be loaded/)
})

test('the leaderboard: per $1M, worth, the presets, and stats nobody tracked', async () => {
  const p = await visit('#lb?s=2025-26&r=pts&c=salary,tov75,height&d=per')
  await p.until('#lbTable .lb-name')
  const cells = () => [...p.d.querySelectorAll('#lbTable tr')].slice(1).map((r) => [...r.querySelectorAll('td')].map((x) => x.textContent.trim()))
  assert.match(p.d.querySelector('#lbTable tr').textContent, /Points per \$1M/)
  const got = cells().map((r) => +r[2].replace(/,/g, '')); assert.ok(got.length === 25 && got.every((x, i) => !i || x <= got[i - 1]), 'most points per $1M first')
  assert.match(p.w.lbEncode(), /d=per/)
  const press = (name) => p.tap([...p.d.querySelectorAll('#lbPresets .lb-preset')].find((x) => x.textContent === name))
  p.w.LB.window = 'l10'
  press('Best contracts, this season')
  await p.until(() => /This season, worth minus pay/.test(p.d.querySelector('#lbTable tr').textContent) && cells().length === 25, 'the worth board')
  assert.equal(p.w.LB.window, 'season')
  assert.ok(cells().every((r) => /^\+\$[\d.]+M$/.test(r[2]) && /^\$/.test(r[3])))
  assert.match(p.d.getElementById('lbHint').textContent, /helps a contender fit its roster under the cap/)
  p.w.LB.cols = ['worthfull', 'salary', 'mpg', 'bpm']; p.w.lbRender(); assert.ok(cells().every((r) => /\d/.test(r[6]) && !/%/.test(r[6])), 'BPM is points')
  // the four numbers most people need are the first under Contract, by themselves, on this list as in WCE Lab
  const first = [...p.d.querySelectorAll('#lbRank optgroup')].find((g) => g.label === 'Contract · Start here')
  assert.deepEqual([...first.querySelectorAll('option')].map((o) => o.value), ['worthfull', 'yearnet', 'dealnet', 'addpg'])
  assert.equal([...p.d.querySelectorAll('#lbRank optgroup')].filter((g) => /^Contract · (Start|More|Titles)/.test(g.label)).reduce((n, g) => n + g.querySelectorAll('option').length, 0), 12, 'the short list')
  // pay is a full-season number: on a Last 10 board it stays, and its column says so
  p.w.LB.window = 'l10'; p.w.lbRender()
  assert.match(p.d.querySelector('#lbTable tr').textContent, /This season, worth minus pay \(full season\)/); assert.equal(cells().length, 25)
  // a season with no salaries: said so, and the copied link still names it
  p.w.LB.window = 'season'; p.w.LB.season = '1980-81'; p.w.lbRender()
  await p.until(() => /No salaries are on file for 1980-81/.test(p.d.getElementById('lbTable').textContent), 'the empty season')
  assert.match(p.w.location.hash, /s=1980-81/)
  // ranking by a column doesn't show it twice, a part-season salary can't top a per-$1M board, and a name opens the card
  Object.assign(p.w.LB, { season: '2015-16', display: 'per', rankKey: 'pts', cols: ['pts', 'salary'] }); p.w.lbRender()
  await p.until(() => cells().length === 25 && cells()[0].length === 4, 'the 2015-16 board')
  assert.ok(!/Sean Kilpatrick/.test(p.d.getElementById('lbTable').textContent))
  p.tap('#lbTable .lb-name'); assert.ok(!p.d.body.classList.contains('lb-open') && !p.d.body.classList.contains('home-open'))
  const q = await visit('#lb?s=2024-25&r=drv&c=drvpts&d=per')      // points on drives: withheld that season
  await q.until('#lbTable .lb-name')
  assert.ok([...q.d.querySelectorAll('#lbTable tr')].slice(1).every((r) => r.querySelectorAll('td')[3].textContent.trim() === '—'))
  assert.deepEqual([...p.errors, ...q.errors], [])
})

// Adam, Dec 28 2026, on Spotrac's pages: "I want to make the contract tab formatted nicer ... fit the style into our own style"
test('the Contract tab: rows that fit a phone, totals that add up, one line that opens, for every kind of contract', async () => {
  const p = await visit('?p=203999&tab=contract'), dir = path.join(PUB, 'contracts', 'p'), of = (id) => JSON.parse(readFileSync(path.join(dir, `${id}.json`), 'utf8'))
  await p.until('#ctab .ct-top')
  const tab = p.d.getElementById('ctab'), money = (t) => (t.match(/\$[\d,]+/g) || []).map((x) => +x.replace(/\D/g, ''))
  if (NOW === '2026-27') {          // by hand: Jokić signed 5 years for $270M; $59,033,114 now, then $62,841,702 if he stays
    assert.match(p.words(tab), /5 years, \$270M\s*Extension, signed Jul 8, 2022/)
    // what he has been paid ends on one bold line that is the rows above it added up (Adam, Dec 29 2026)
    const paid = [...tab.querySelectorAll('.ct-paid .ct-yr')].map((e) => +(p.words(e).match(/\$([\d,]{6,})/)?.[1] || '0').replace(/,/g, '')), all = p.words(tab.querySelector('.ct-paid .ct-all'))
    assert.ok(paid.length > 5 && all === `Total career earnings$${paid.reduce((x, y) => x + y, 0).toLocaleString('en-US')}`, all)
    assert.match(p.words(tab.querySelector('.ct-owed')), /2 seasons left, this one included\. 2027-28 is his choice\..*\$59,033,114.*\$62,841,702.*Total\s*\$121,874,816/)
    assert.equal(of(203999).history.reduce((t, r) => t + r.salary, 59033114), 361689823)
  }
  // a tap on a season shows its sources, another puts them away
  const b = tab.querySelector('.ct-paid .ct-tap'), src = b.nextElementSibling
  p.tap(b); assert.ok(src.classList.contains('ct-show') && b.getAttribute('aria-expanded') === 'true' && src.querySelector('a[href^="https://"]')); p.tap(b); assert.ok(!src.classList.contains('ct-show'))
  // one player of every kind on file, and every one with something unusual
  const seen = new Set(), pick = []
  for (const x of JSON.parse(file('savant-current.json')).data[NOW].players) {
    if (!existsSync(path.join(dir, `${x.id}.json`))) continue
    const d = of(x.id), c = d.current, k = [c?.type, c?.salary == null, d.extension?.status.replace(/ from.*/, ''), d.years.map((y) => y.option).join(), d.dead_money_elsewhere.length > 0, !!d.ruling, !!d.team_line?.incomplete, d.history.some((r) => r.salary == null)]
    const fresh = k.map((v, i) => `${i}${v}`).filter((v) => !seen.has(v)); if (fresh.length) { fresh.forEach((v) => seen.add(v)); pick.push(d) }
  }
  assert.ok(pick.length > 12, `${pick.length} kinds`)
  for (const d of [...pick, of(893), of(2544)]) {
    p.w.selectPlayer(d.id); await p.until(() => p.w.eval('cur')?.id === d.id && tab.querySelector('.ct-top'), d.name)
    p.w.svContract.load(d.id); await p.until(() => tab.querySelector('.ct-top') && tab.querySelectorAll('.ct-paid .ct-yr').length >= new Set(d.history.map((r) => r.season)).size, d.name)
    const h = tab.innerHTML, paid = tab.querySelector('.ct-paid')
    assert.ok(!/NaN|undefined|Infinity|null|\[object/.test(h), `${d.name}: ${h.match(/.{60}(NaN|undefined|Infinity|null|\[object).{20}/)?.[0]}`)
    assert.equal(tab.querySelectorAll('table').length, 0, `${d.name}: a table scrolls sideways on a phone`)
    assert.ok(tab.querySelectorAll('details').length === 1 && !tab.querySelector('select'), d.name)
    for (const i of tab.querySelectorAll('[style*="width:"]')) assert.ok(parseFloat(i.style.width) >= 0 && parseFloat(i.style.width) <= 100, `${d.name}: a bar ${i.style.width} wide`)
    const say = paid && money(paid.querySelector('.ct-say')?.textContent || '')[0]
    if (say) assert.equal([...paid.querySelectorAll('.ct-tap .m')].reduce((t, e) => t + (money(e.textContent)[0] || 0), 0), say, `${d.name}: the seasons add up to the total`)
    const owed = tab.querySelector('.ct-owed'), sum = owed?.querySelector('.ct-sum')
    if (sum) assert.equal([...owed.querySelectorAll('.ct-tap .m')].reduce((t, e) => t + (money(e.textContent)[0] || 0), 0), money(sum.textContent)[0], `${d.name}: what he is owed adds up`)
  }
  assert.deepEqual(p.errors, [])
})

test('the Contract tab: an extension says when it starts, a signing with no date or team on file still has its line', async () => {
  const d = JSON.parse(file('contracts/p/203999.json')), base = { team: 'DEN', team_name: 'Denver Nuggets', total_basis: 'as reported' }
  d.contracts = [{ ...base, start: '2023-24', signed: '2022-07-08', signed_in: '2022-23', type: 'extension', years: 5, total: 270e6, current: true },
    { ...base, start: '2019-20', signed: null, signed_in: '2018-19', type: 'extension', years: null, total: null, current: false },
    { ...base, start: '2018-19', signed: '2018-07-09', type: 'free agent', years: 5, total: 144279013, current: false },
    { start: null, team: null, team_name: null, signed: null, type: 'rookie_scale', years: null, total: null, current: false }]
  const p = await visit('?p=203999&tab=contract', (f) => f === 'contracts/p/203999.json' ? JSON.stringify(d) : undefined)
  await p.until('#ctab .ct-deals')
  const rows = [...p.d.querySelectorAll('#ctab .ct-dl')].map((e) => p.words(e).trim())
  assert.match(rows[0], /Extension\s*Jul 8, 2022, from 2023-24\s*\$270M\s*5 seasons/)
  assert.match(rows[1], /Extension\s*2018-19, from 2019-20\s*terms not on file/)
  assert.match(rows[2], /Free agent deal\s*Jul 9, 2018\s*\$144M/)
  assert.match(rows[3], /Rookie deal\s*date not on file\s*terms not on file/)
  assert.ok(!/null|undefined|NaN/.test(p.d.getElementById('ctab').innerHTML)); assert.deepEqual(p.errors, [])
})

// B502, Curry's deals as the contract build now writes them: the line at the top says when the extension he signed starts
test('the Contract tab: the top says when a signed extension starts', async () => {
  const d = JSON.parse(file('contracts/p/201939.json')), row = (start, signed, signed_in, years, total, current = false) => ({ start, team: 'GSW', team_name: 'Golden State Warriors', signed, signed_in, type: 'extension', years, total, total_basis: 'as reported', current })
  Object.assign(d, { season: '2026-27', current: { ...d.current, type: 'extension', signed: '2026-09-25' }, contracts: [row('2027-28', '2026-09-25', '2026-27', 2, 115856000, true), row('2026-27', null, '2024-25', 1, 62587158)] })
  const p = await visit('?p=201939&tab=contract', (f) => f === 'contracts/p/201939.json' ? d : undefined)
  await p.until('#ctab .ct-top')
  assert.match(p.words(p.d.querySelector('#ctab .ct-top')), /2 years, \$116M\s*Extension, signed Sep 25, 2026, starts in 2027-28/)
  assert.deepEqual(p.errors, [])
})
