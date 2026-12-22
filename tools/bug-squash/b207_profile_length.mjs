// tools/bug-squash/b207_profile_length.mjs — B207: nba_get_player_profile's text outgrew its budget, unseen.
//
//   node --test tools/bug-squash/b207_profile_length.mjs     (about a minute)
//
// Root cause: every card line named both pools again ("league 99th, vs. centers 97th"), so each new stat paid for the
// phrase again, and the only size check (tools/savant-mcp/check.mjs) read one player. Jokić was under 14,000 characters
// until Dec 18, 2026; other players were past it by Nov 22.
// This reads every profile there is:
//   1. LENGTH: the longest text, whoever's it is, stays under the budget.
//   2. NOTHING LOST: every stat's value, both percentiles and every flag are in the text, as the structured half has them.
//   3. THE CAUSE: the position pool is named in the legends, not on every line.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { buildSavantApi } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const BUDGET = 14000 // the budget in tools/savant-mcp/check.mjs, held there for one player
// The same-age pools are asked for by name and add a third percentile to each card stat, and a line saying what it is.
const SAME_AGE_BUDGET = 14500
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
const files = JSON.parse(JSON.stringify(buildSavantApi({ data: readSavantDataForChecks(PUB), html, valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const latest = files.meta.latestSeason

const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  const own = url.match(/^\/savant-api\/basketball\/v1\/(meta|players|seasons\/(.+))\.json$/)
  const f = path.join(PUB, url)
  const body = own ? JSON.stringify(own[2] ? files.seasons[own[2]] : files[own[1]]) : f.startsWith(PUB) && existsSync(f) ? readFileSync(f) : null
  res.writeHead(body ? 200 : 404, { 'content-type': 'application/json' })
  res.end(body || '')
})

let profile
const warn = console.error
before(async () => {
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  // B207_MODULE runs the same checks on another copy of the section (an old one, to see them fail).
  profile = (await import(process.env.B207_MODULE || '../../api/_basketball.js')).playerProfile
  console.error = (...a) => { if (!/contracts\/p\/|savant-ext\/s\//.test(String(a[0]))) warn(...a) } // players with no contract on file
})
after(() => { console.error = warn; cdn.close(); cdn.closeAllConnections() })

async function* everyProfile(seasons, pools = ['standard']) {
  for (const season of seasons) {
    for (const row of files.seasons[season].players) {
      for (const window of ['season', ...Object.keys(row.w || {})]) {
        for (const pool of pools) yield { who: `${row.name}, ${season}, ${window}, ${pool}`, ...(await profile({ player: String(row.id), season, window, pool })) }
      }
    }
  }
}
async function longest(profiles) {
  const top = { n: 0 }
  for await (const p of profiles) if (p.text.length > top.n) Object.assign(top, { n: p.text.length, who: p.who })
  return top
}

test('the longest profile of any player, season and window is under the budget', async () => {
  const top = await longest(everyProfile(files.meta.seasons))
  console.log(`      longest: ${top.who}: ${top.n.toLocaleString('en-US')} characters`)
  assert.ok(top.n > 5000, 'suspiciously short')
  assert.ok(top.n < BUDGET, `${top.who}: ${top.n} characters`)
})

test('with a same-age percentile added, the longest is still under its budget', async () => {
  const top = await longest(everyProfile(files.meta.seasons.slice(0, 2), ['same_age', 'same_age_position']))
  console.log(`      longest: ${top.who}: ${top.n.toLocaleString('en-US')} characters`)
  assert.ok(top.n < SAME_AGE_BUDGET, `${top.who}: ${top.n} characters`)
})

test('the short lines still say everything: value, percentiles, likely value and flags of every stat', async () => {
  const seen = { card: 0, added: 0, low: 0, likely: 0, neutral: 0, atMost: 0, third: 0, notTracked: 0, withheld: 0 }
  const seasons = [...new Set([latest, files.meta.seasons[1], '2015-16', '1999-00', '1985-86'])]
  for await (const { who, structured: s, text } of everyProfile(seasons, ['standard', 'same_age_position'])) {
    const third = !!s.pools.selected
    const lines = new Set(text.split('\n'))
    const vs = s.pools.position_label
    assert.ok(text.includes(`value (league percentile / vs. ${vs} percentile${third ? ' / same-age percentile' : ''}). The pools are the ${s.pools.league} qualified players in ${s.season} and the ${s.pools.position} qualified ${vs}.`), `${who}: the pools are named, with their sizes`)
    const cells = (x, t) => `(${[x.league_percentile, x.position_percentile, ...(t ? [x.pool_percentile] : [])].map((p) => p ?? 'n/a').join('/')})`
    for (const x of s.stats) {
      const where = `${who}: ${x.key}`
      if (x.added) {
        const b = x.at_most ? '≤' : ''
        const [l, p] = [x.league_percentile, x.position_percentile].map((v) => b + (v ?? '–'))
        const want = `${x.label} ${b ? 'at most ' : ''}${x.display}${x.range_90 ? ` ±${x.range_90.plus_minus.toFixed(1)}` : ''} (${l}/${p})${x.low_sample ? '*' : ''}${x.neutral ? '^' : ''}`
        assert.ok([`${want};`, `${want}\n`].some((w) => text.includes(w)), `${where}: "${want}"`)
        seen.added++
        if (x.range_90) assert.ok(text.includes('± = the 90% range for his true value.'), where)
        if (x.neutral) { seen.neutral++; assert.ok(text.includes('^ = context, no better direction'), where) }
        if (x.at_most) seen.atMost++
      } else {
        const st = x.likely_to_settle
        const tags = [x.lower_is_better && 'lower is better', x.low_sample && `low sample${x.settles_around ? `: settles around ${x.settles_around.sample.toLocaleString('en-US')} ${x.settles_around.unit}` : ''}`].filter(Boolean)
        const want = `- ${x.label}: ${x.display} ${cells(x, third)}${st ? `; likely ${st.display} ${cells(st)}` : ''}${tags.length ? ` [${tags.join(', ')}]` : ''}`
        assert.ok(lines.has(want), `${where}: "${want}"`)
        seen.card++
        if (third) seen.third++
        if (st) { seen.likely++; assert.match(text, /^"likely": where a small-sample number is likely to settle\./m, where) }
      }
      if (x.low_sample) { seen.low++; assert.match(text, /^"low sample" \(or \*\): below the stat's settle point/m, where) }
    }
    if (s.stats.some((x) => x.added)) assert.ok(text.includes(`(value, then league / vs. ${vs} percentile; * = low sample`), `${who}: the added stats name their pools too`)
    for (const m of s.not_tracked) { seen.notTracked++; assert.ok(text.includes(`${m.label} (since ${m.since})`), `${who}: ${m.key} not tracked`) }
    for (const m of s.withheld || []) { seen.withheld++; assert.ok(text.includes(m.label) && text.includes(m.reason), `${who}: ${m.key} withheld`) }
    if (!s.player.qualified) assert.match(text, /^He did not qualify for those pools/m, who)
    // The cause: naming the pool costs the same few mentions however many stats there are.
    const named = text.split(`vs. ${vs}`).length - 1
    assert.ok(named <= 4, `${who}: names "vs. ${vs}" ${named} times`)
  }
  console.log(`      ${Object.entries(seen).map(([k, n]) => `${k} ${n.toLocaleString('en-US')}`).join(', ')}`)
  for (const k of ['card', 'added', 'low', 'third', 'notTracked']) assert.ok(seen[k] > 100, `suspiciously few: ${k} ${seen[k]}`)
})
