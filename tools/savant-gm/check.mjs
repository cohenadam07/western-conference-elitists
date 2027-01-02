// Check for GM Savant: the files pipeline/basketball/gm/build_page.py writes under public/gms/, the page that draws
// them (public/gm-savant.html), and the connector section (api/_gm.js) that quotes them.
//
//   node --test tools/savant-gm/check.mjs        (npm run check:savant-gm)
//
// What it holds:
//   1. the files are whole: the index lists every GM once and each has a file; every file is valid JSON (no NaN);
//      every decision has an id, a date, a grade version and grades that are numbers or null; ids are unique
//   2. the numbers add up: each spell's GM Value Added is production (from luck-adjusted margin) plus what he left
//      minus what he inherited, at every discount rate, and the player-value line the same with production from
//      player value; the boards are in order and point at real spells; a photo always has its credit line
//   3. the page: its script parses, every explainer key it opens exists, every explainer has its four parts
//   4. the connector answers all five tools through a real MCP client, against these very files, and every number
//      it quotes is read back from the files
// The pipeline's own invariants (ledger balance, conservation, frozen grades, credit sums, sources) are
// pipeline/basketball/gm/test_gm.py: they read the pipeline's working files, which a fresh checkout does not have.
//
// No network, no keys. Takes a few seconds.

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const GMS = path.join(ROOT, 'public', 'gms')
const raw = (p) => (p.endsWith('.gz') ? gunzipSync(readFileSync(p)).toString('utf8') : readFileSync(p, 'utf8'))
const readJson = (p) => JSON.parse(raw(p))
const gz = (p) => (existsSync(p) ? p : existsSync(p + '.gz') ? p + '.gz' : null)
const RATES = ['0.0', '0.05', '0.1', '0.2']

const index = readJson(path.join(GMS, 'index.json.gz'))
const files = Object.fromEntries(index.people.map((p) => [p.file, path.join(GMS, 'g', `${p.file}.json.gz`)]))
const pages = Object.fromEntries(Object.entries(files).filter(([, f]) => existsSync(f)).map(([k, f]) => [k, readJson(f)]))

// ---- 1. the files ---------------------------------------------------------------------------
test('the index lists every GM once and every GM has a file', () => {
  const ids = index.people.map((p) => p.id)
  assert.equal(new Set(ids).size, ids.length, 'a GM is listed twice')
  for (const p of index.people) assert.ok(pages[p.file], `no file for ${p.name}`)
  assert.ok(index.people.length > 200, 'the index should hold every front-office head since 1979-80 (211 in November 2026)')
  // the page says the code's version before the data loads; the files catch up at the first refresh after a release merges
  const code = /^VERSION = '(\d+\.\d+\.\d+)'/m.exec(readFileSync(path.join(ROOT, 'pipeline', 'basketball', 'gm', 'build_page.py'), 'utf8'))[1]
  assert.ok(['1.1.0', '1.2.0', '2.0.0', code].includes(index.meta.version), `version ${index.meta.version}`)
  const page = readFileSync(path.join(ROOT, 'public', 'gm-savant.html'), 'utf8')
  for (const id of ['ver', 'footVer']) assert.match(page, new RegExp(`id="${id}"[^>]*>v${code.replaceAll('.', '\\.')}<`), `${id} before the data loads`)
  assert.equal(index.meta.salaries.available, true, 'salaries are in')
  assert.ok(index.meta.games_through && index.meta.through, 'the index says how current it is')
})

// Nov 25, 2026: moves agreed the same day kept whatever order grading produced, so three refreshes with no news
// rewrote every season file. The order is now fixed (agreed, then id) and the ids are unique, so it cannot vary.
test('the Data Room decision tables are in a fixed order: agreed, then id, ids unique', () => {
  const dir = path.join(GMS, 'data', 'gm_decisions')
  const seen = new Set()
  for (const f of readdirSync(dir).filter((x) => x.endsWith('.json.gz'))) {
    const rows = readJson(path.join(dir, f)).rows
    for (let i = 0; i < rows.length; i++) {
      assert.ok(!seen.has(rows[i][0]), `${f}: decision ${rows[i][0]} is listed twice`)
      seen.add(rows[i][0])
      if (i) assert.ok(rows[i - 1][1] < rows[i][1] || (rows[i - 1][1] === rows[i][1] && rows[i - 1][0] < rows[i][0]), `${f}: row ${i} is out of order (agreed, then id)`)
    }
  }
  assert.ok(seen.size > 30000, `only ${seen.size} decisions in the Data Room tables`)
})

// Dec 22, 2026: a team's own picks no trade had named were listed as "None"
test('every player and pick on a card has a name', () => {
  for (const [file, g] of Object.entries(pages)) {
    for (const s of g.spells) {
      for (const k of ['inherited_list', 'left_list', 'picks_owned']) {
        for (const a of s[k] || []) assert.ok(a.label && !/^(None|null|undefined)$/.test(a.label), `${file}: ${k} lists ${a.id} as ${a.label}`)
      }
      for (const p of s.portfolio) assert.ok(p.top.every((x) => x && x !== 'None'), `${file}: portfolio ${p.date} names an asset ${p.top}`)
    }
  }
})

test('every file is valid JSON with no NaN, and every decision is whole', () => {
  for (const [file, f] of Object.entries(files)) {
    const text = raw(f)
    assert.ok(!/\bNaN\b/.test(text), `${file}: NaN (not JSON; a browser could not open it)`)
    const g = pages[file]
    const ids = g.decisions.map((d) => d.id)
    assert.equal(new Set(ids).size, ids.length, `${file}: a decision is listed twice`)
    for (const d of g.decisions) {
      assert.match(d.date, /^\d{4}-\d{2}-\d{2}$/, `${file}: decision without a date`)
      assert.ok(d.grade_version, `${file} ${d.id}: no grade version`)
      for (const k of ['at_time', 'turned_out']) assert.ok(d[k] === null || Number.isFinite(d[k]), `${file} ${d.id}: ${k} is ${d[k]}`)
      assert.ok(d.source_text || d.label, `${file} ${d.id}: no source text or label`)
    }
  }
})

// ---- 2. the numbers -------------------------------------------------------------------------
test('GM Value Added is production plus what he left minus what he inherited minus his luck in the draft and his payroll, at every rate', () => {
  let n = 0, lucky = 0
  for (const g of Object.values(pages)) {
    for (const s of g.spells) {
      if (!s.gm_value_added) continue
      const halves = index.boards.all[0].turned_out      // since Dec 29 2026 his luck in the draft is off both halves too, so the headline is their average
      for (const k of RATES) {
        const left = s.left[k], inh = s.inherited[k], luck = s.pick_luck ? s.pick_luck[k] : 0, spent = s.payroll || 0      // payroll: since Dec 24 2026
        if (luck) lucky++
        // production is undiscounted within the spell (what the team did then); the edges are discounted
        assert.ok(Math.abs(s.gm_value_added[k] - (s.produced_margin_adj + left - inh - luck - spent)) < 0.6, `${g.name} ${s.team}: headline at ${k}`)
        assert.ok(Math.abs(s.gm_value_added_player[k] - (s.produced_above_average + left - inh - luck - spent)) < 0.6, `${g.name} ${s.team}: player line at ${k}`)
        assert.ok(Math.abs(s.gm_value_added_at_time[k] - (s.produced_margin_adj + s.left_at_time[k] - s.inherited_at_time[k] - (halves ? luck : 0) - spent)) < 0.6, `${g.name} ${s.team}: at the time at ${k}`)
        if (s.end == null && index.meta.version < '2.0.1') {       // the files until the first refresh with B458
          assert.equal(s.gm_value_added[k], s.gm_value_added_at_time[k], `${g.name}: an active GM's headline was his projection`)
          continue
        }
        assert.ok(Math.abs(s.gm_value_added_turned_out[k] - (s.produced_margin_adj + s.left_turned_out[k] - s.inherited_turned_out[k] - (halves ? luck : 0) - spent)) < 0.6, `${g.name} ${s.team}: as it turned out at ${k}`)
        // B458: one rule for everyone. Until Dec 22 2026 a GM in office was charged for what he inherited as projected on his first day
        // Since Dec 23 2026 what he took over and left count half as they looked that day and half as they turned out
        if (s.pick_luck) for (const x of ['left', 'inherited']) assert.ok(Math.abs(s[x][k] - (s[`${x}_at_time`][k] + s[`${x}_turned_out`][k]) / 2) < 0.11, `${g.name} ${s.team}: ${x} is not half and half at ${k}`)
        else assert.equal(s.gm_value_added[k], s.gm_value_added_turned_out[k], `${g.name} ${s.team}: the headline is as it turned out`)
        if (s.end == null) assert.equal(s.left[k], s.left_at_time[k], `${g.name}: what a GM in office holds is today's roster, on projection`)
      }
      n++
    }
  }
  assert.ok(n > 250, `only ${n} spells carry a headline`)
  if (index.boards.all[0].moves || index.boards.all[0].best) assert.ok(lucky > 500, `only ${lucky} headlines have any luck in the draft taken out`)
})

test('the boards are in order and point at real spells', () => {
  for (const [board, rows] of Object.entries(index.boards)) {
    assert.ok(rows.length > 5, `${board} board is short`)
    // ranked by the blend at the default (points + lambda x expected titles added), which must be just that
    const lam = index.meta.titles.lambda
    for (let i = 1; i < rows.length; i++) assert.ok(rows[i - 1].blended >= rows[i].blended, `${board} board out of order at ${i}`)
    for (const r of rows) assert.ok(Math.abs(r.blended - (r.gva + lam * r.titles_added)) < 0.6, `${board}: ${r.name}'s blend is not points + lambda x titles`)
    for (const r of rows) {
      const g = pages[r.file]
      assert.ok(g, `${board}: ${r.name} has no file`)
      const s = g.spells.find((x) => x.team === r.team && x.start === r.start)
      assert.ok(s, `${board}: ${r.name} ${r.team} ${r.start} is not one of his spells`)
      const card = board === 'at_time' ? s.gm_value_added_at_time : s.gm_value_added      // (at_time: a board of its own until 2.0.1)
      if (r.turned_out) {      // the other two ways the page ranks by are his card's own numbers
        const o = s.on_the_day, T = s.titles_added_turned_out
        assert.deepEqual(r.turned_out, [s.gm_value_added_turned_out['0.05'], T], `${board}: ${r.name}'s turned out is not his card's`)
        assert.ok(Math.abs((s.gm_value_added_at_time['0.05'] + r.turned_out[0]) / 2 - r.gva) < 0.11 && Math.abs((s.titles_added_at_time + T) / 2 - r.titles_added) < 0.0002, `${board}: ${r.name}'s score is not the average of its two halves`)
        // at the time: his moves as projected the day he made each, by kind, with no roster, game or result in it; none for a job mostly before projections
        assert.deepEqual(r.at_time, o.ranked ? [o.points, o.titles] : null, `${board}: ${r.name}'s at the time is not his card's`)
        assert.ok(Math.abs(Object.values(r.at_by).reduce((a, b) => a + b, 0) - o.points) < 0.21 && (o.ranked || !o.moves || o.not_projected > 0.25 * o.moves), `${board}: ${r.name}'s kinds of move do not add up`)
        if (board === 'active') assert.ok(r.at_time || !o.moves, `${r.name} is in office and has no place at the time`)
      } else assert.ok(index.meta.version < '2.0.1' || !r.at_time, `${board}: ${r.name} has one half and not the other`)
      assert.ok(card && Math.abs(card['0.05'] - r.gva) < 0.6, `${board}: ${r.name}'s board number is not his card's`)
    }
    if (board === 'active') assert.ok(rows.every((r) => r.end == null), 'the active board lists a GM no longer in office')
  }
})

// Dec 22, 2026: each season's place among the teams that year, and every pick a team owns or owes
// B643 (Dec 30, 2026): these checks took it that thirty teams means thirty GMs in office. Milwaukee let Jon Horst go on Dec 22 and named
// nobody, and every check run went red. A team may be between GMs; a card missing for any other reason must still fail.
const allSpells = Object.values(pages).flatMap((g) => g.spells.map((s) => ({ ...s, who: g.name })))
const DAY = 86400000
const FILE_CODE = { BKN: 'BRK', CHA: 'CHO', PHX: 'PHO' }       // pick ids keep the source's team codes
/** The teams between GMs: {team: the spells that ended last}. Throws when a team has nobody in office and is not a vacancy. named: the
 *  index's list (credit.py's, from the first refresh after B643); without it, a vacancy is a team whose last man left within the year. */
function betweenGms(spells, named, today) {
  const teams = new Set(spells.flatMap((s) => (s.active || (s.season_ranks || []).some((r) => r.so_far) ? [s.team] : [])))
  assert.equal(teams.size, 30, `${teams.size} teams have a GM in office or one who left this season`)
  const out = {}
  for (const t of teams) if (!spells.some((s) => s.team === t && s.active)) {
    const gone = spells.filter((s) => s.team === t && s.end)
    const end = gone.map((s) => s.end).sort().at(-1)
    out[t] = gone.filter((s) => s.end === end)
    if (!named) { assert.ok(end && Date.parse(today) - Date.parse(end) < 365 * DAY, `${t}: nobody in office, and the last card ended ${end}`); continue }
    const v = named.find((x) => x.team === t)
    assert.ok(v, `${t}: nobody in office, and no open vacancy is named`)
    assert.ok(out[t].some((s) => s.who === v.left) && Date.parse(v.since) - Date.parse(end) === DAY, `${t}: ${v.left} left before ${v.since}, and the last card is ${out[t].map((s) => s.who)}, to ${end}`)
  }
  for (const v of named || []) assert.ok(out[v.team], `${v.team} is named as vacant, and a card is in office`)
  return out
}
const vacant = () => betweenGms(allSpells, index.meta.open_vacancies, index.meta.generated.slice(0, 10))

test('a team may be between GMs, and any other missing card fails', () => {
  const open = vacant()
  const okc = allSpells.find((s) => s.active && !open[s.team] && allSpells.filter((x) => x.active && x.team === s.team).length === 1)      // any one-GM team in office
  const [today, since] = [index.meta.generated.slice(0, 10), new Date(Date.parse(index.meta.generated.slice(0, 10)) - 3 * DAY).toISOString().slice(0, 10)]
  const rest = allSpells.filter((s) => s !== okc)
  const left = { ...okc, active: false, end: new Date(Date.parse(since) - DAY).toISOString().slice(0, 10) }
  const named = [...Object.keys(open).map((t) => ({ team: t, left: open[t][0].who, since: new Date(Date.parse(open[t][0].end) + DAY).toISOString().slice(0, 10) }))]
  const his = { team: okc.team, left: okc.who, since }
  assert.ok(betweenGms([...rest, left], [...named, his], today)[okc.team], 'a dated exit with nobody named since is a vacancy')
  assert.ok(betweenGms([...rest, left], undefined, today)[okc.team])
  assert.throws(() => betweenGms(rest, named, today), /teams have a GM/, 'his card is lost')
  assert.throws(() => betweenGms(rest, undefined, today), /teams have a GM/)
  assert.throws(() => betweenGms([...rest, left], named, today), /no open vacancy is named/, 'gone, and nobody said so')
  assert.throws(() => betweenGms(allSpells, [...named, his], today), /a card is in office/, 'called vacant, and he is in office')
  assert.throws(() => betweenGms([...rest, { ...left, end: today }], [...named, his], today), /left before/, 'the days do not meet')
})

test('every tenure carries its season ranks, and a season is its floor plus its books, less its payroll', (t) => {
  if (index.meta.version < '2.0.0') return t.skip('the files are from before 2.0.0: the first refresh adds these')
  const now = Math.max(...allSpells.flatMap((s) => (s.season_ranks || []).map((r) => r.season)))
  for (const g of Object.values(pages)) for (const s of g.spells) {
    assert.ok(Array.isArray(s.season_ranks), `${g.name} ${s.team}: no season ranks`)
    for (const r of s.season_ranks) {
      assert.ok(r.rank >= 1 && r.rank <= r.of && r.of >= 22 && r.of <= 30, `${g.name} ${r.season}: ${r.rank} of ${r.of}`)
      assert.ok(Math.abs(r.value - r.floor - r.books + (r.payroll || 0)) < 0.11 && Math.abs(r.books - (r.closed - r.opened)) < 0.11, `${g.name} ${r.season}: the parts do not add up`)
      // under way: this season alone, the last on his card, and he is in office or left during it (so its July 1 was his)
      if (r.so_far) assert.ok(r.season === now && r === s.season_ranks.at(-1) && (s.active || s.end > `${now - 1}-07-01`), `${g.name} ${r.season}: only the season under way is "so far", for a man in office in it`)
    }
  }
})

test('the pick ledger places all 420 picks once, and only on front offices in charge now or the last one out of an open job', (t) => {
  if (index.meta.version < '2.0.0') return t.skip('the files are from before 2.0.0: the first refresh adds these')
  // A team between GMs: its picks are on the card of whoever left last (since Dec 30, 2026; meta.open_job_picks says the files are that new).
  // In older files they are on no card, so they are placed from the others': the ones they owe it, and its own, less those another team
  // holds or the league took. tests_pickledger.py checks its whole ledger from out/ (B643).
  const gone = vacant(), open = index.meta.open_job_picks ? {} : gone, owed = [], fromOpen = new Set()
  const shows = (s) => s.active || (index.meta.open_job_picks && (gone[s.team] || []).some((x) => x.start === s.start && x.end === s.end))
  const held = [], taken = new Set(), seen = new Map()       // two people can share a team (Denver): one ledger, the same on both cards
  for (const g of Object.values(pages)) for (const s of g.spells) {
    assert.equal(!!s.pick_ledger, !!shows(s), `${g.name} ${s.team}: a ledger where there should be none, or none where there should be`)
    if (!s.pick_ledger) continue
    if (seen.has(s.team)) { assert.deepEqual(s.pick_ledger, seen.get(s.team), `${s.team}: two cards, two ledgers`); continue }
    seen.set(s.team, s.pick_ledger)
    for (const r of s.pick_ledger.rows) {
      if (['own', 'from'].includes(r.kind)) held.push(r.id); else if (r.kind === 'taken') taken.add(r.id)
      if (r.kind === 'owed') owed.push([r.id, r.team])
      if (r.kind === 'from' && open[r.team]) fromOpen.add(r.id)
    }
  }
  const years = [...new Set([...seen.values()].flatMap((l) => l.rows.map((r) => r.year)))]
  assert.equal(seen.size + Object.keys(open).length, 30, 'a ledger for every team but the ones between GMs')
  assert.equal(years.length, 7, 'seven drafts')
  assert.equal(new Set(held).size, held.length, 'a pick is held twice')
  for (const [id, to] of owed) assert.ok(open[to] ? !held.includes(id) : seen.get(to).rows.some((r) => r.id === id && r.kind === 'from'), `${id}: owed to ${to}, and not on its ledger`)
  const theirs = [...owed.filter(([, to]) => open[to]).map(([id]) => id)]
  for (const t of Object.keys(open)) for (const y of years) for (const n of [1, 2]) {
    const id = `pick:${y}:${n}:${FILE_CODE[t] || t}`
    if (!fromOpen.has(id) && !taken.has(id)) theirs.push(id)
  }
  assert.equal(new Set([...held, ...theirs]).size, held.length + theirs.length, 'a pick is held twice, once by a team between GMs')
  assert.equal(new Set([...held, ...taken, ...theirs]).size, 420, 'thirty teams, two rounds, seven drafts')
})

test('a photo always carries its credit line', () => {
  for (const p of index.people) if (p.photo) assert.ok(p.photo.src && p.photo.credit, `${p.name}: a photo without a credit line`)
})

// ---- 3. the page ----------------------------------------------------------------------------
test('the page script parses, and every explainer it opens exists and is whole', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'gm-savant.html'), 'utf8')
  const scripts = [...html.matchAll(/<script(?![^>]*src=)[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1])
  assert.ok(scripts.length, 'no inline script')
  for (const src of scripts) assert.doesNotThrow(() => new Function(src))
  const m = html.match(/const EXPL = (\{[\s\S]*?\n ?\});\n/)
  assert.ok(m, 'the explainers are not inlined')
  const EXPL = JSON.parse(m[1])
  const used = new Set([...html.matchAll(/info\('([a-z0-9_]+)'/g)].map((x) => x[1]))
  for (const k of used) assert.ok(EXPL[k], `the page opens explainer ${k}, which does not exist`)
  // the rest reach info() through pbar/vbar's key and the skill picker's table: each must be wired somewhere
  const code = scripts.join('\n').replace(/const EXPL = \{[\s\S]*?\n ?\};/, '')
  for (const k of Object.keys(EXPL)) assert.ok(code.includes(`'${k}'`) || html.includes(`data-x="${k}"`), `explainer ${k} is never opened from the page`)
  for (const m of html.matchAll(/data-x="([a-z0-9_]+)"/g)) assert.ok(EXPL[m[1]], `a button opens explainer ${m[1]}, which does not exist`)
  assert.ok(!/\{\{[a-z_]+\}\}/.test(html), 'a number placeholder was left unfilled')
  // details open on a tap (phones have no hover): no title= tooltips in the script's markup, and the tap targets exist
  assert.ok(!/title="\$\{/.test(code), 'a detail is still a hover-only title attribute')
  for (const f of ['openTip', 'openExpl']) assert.ok(code.includes(`function ${f}(`), f)
  assert.ok(/addEventListener\('click'[\s\S]{0,400}\.tipb/.test(code), 'no tap handler for the detail buttons')
  for (const [k, e] of Object.entries(EXPL)) for (const part of ['tldr', 'what', 'how', 'data', 'limits']) assert.ok(e[part] && e[part].trim().length >= 5, `explainer ${k} lacks "${part}"`)
  // the bold line at the top (Adam, Dec 30 2026): one short sentence or two, said once
  for (const [k, e] of Object.entries(EXPL)) assert.ok(e.tldr.length <= 110 && /[.]$/.test(e.tldr) && !/—/.test(e.tldr), `explainer ${k}: its bold line is ${e.tldr.length} characters: "${e.tldr}"`)
  assert.equal(new Set(Object.values(EXPL).map((e) => e.tldr)).size, Object.keys(EXPL).length, 'two explainers have the same bold line')
})

// The review copy (pipeline/basketball/gm/page/EXPLAINERS.md) must say what the page says. It is read here from the
// explainers the shipped page carries, not from assemble.py's sources: a second reading by different code.
// (Before Dec 9 2026 the copy was a week stale: 4,644 points a title where the page said 4,823.)
test('EXPLAINERS.md is the page\'s own explainers, word for word', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'gm-savant.html'), 'utf8')
  const EXPL = JSON.parse(html.match(/const EXPL = (\{[\s\S]*?\n ?\});\n/)[1])
  const md = readFileSync(path.join(ROOT, 'pipeline', 'basketball', 'gm', 'page', 'EXPLAINERS.md'), 'utf8')
  const sections = md.split(/\n(?=## )/).slice(1)
  assert.equal(sections.length, Object.keys(EXPL).length, 'EXPLAINERS.md and the page have different numbers of explainers: rerun page/assemble.py')
  Object.values(EXPL).forEach((e, i) => {
    const want = `## ${e.title}\n\n**${e.tldr}**\n\n**What it is.** ${e.what}\n\n**How it's calculated.** ${e.how}\n\n**The data.** ${e.data}\n\n**Limits.** ${e.limits}`
    assert.equal(sections[i].trim(), want.trim(), `EXPLAINERS.md differs from the page at "${e.title}": rerun page/assemble.py`)
  })
})

// ---- 4. the connector -----------------------------------------------------------------------
let server, client
before(async () => {
  server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split('?')[0])
    const f = gz(path.join(ROOT, 'public', url))
    if (!f) { res.statusCode = 404; return res.end('not found') }
    res.setHeader('content-type', 'application/json'); res.end(f.endsWith('.gz') ? gunzipSync(readFileSync(f)) : readFileSync(f))
  })
  await new Promise((r) => server.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  const mod = await import('../../api/_gm.js')
  const srv = new McpServer({ name: 't', version: '0' })
  for (const t of mod.tools) srv.registerTool(t.name, t.config, async (a) => { try { const { text, structured } = await t.run(a); return { content: [{ type: 'text', text }], structuredContent: structured } } catch (e) { return { isError: true, content: [{ type: 'text', text: e.message }] } } })
  const [a, b] = InMemoryTransport.createLinkedPair()
  await srv.connect(a)
  client = new Client({ name: 'check', version: '0' })
  await client.connect(b)
})
after(async () => { await client?.close(); server?.close() })
const call = async (name, args) => { const r = await client.callTool({ name, arguments: args }); assert.ok(!r.isError, `${name}: ${r.content?.[0]?.text}`); return { ...r, text: r.content.map((c) => c.text).join('\n') } }

test('the five tools are listed', async () => {
  const names = (await client.listTools()).tools.map((t) => t.name).sort()
  assert.deepEqual(names, ['nba_get_gm_profile', 'nba_gm_asset_tree', 'nba_gm_decisions', 'nba_gm_leaders', 'nba_search_gms'])
})

test('a profile quotes the card: headline, rank pool and the page', async () => {
  const presti = index.people.find((p) => p.name === 'Sam Presti')
  const r = await call('nba_get_gm_profile', { gm: 'Sam Presti' })
  const card = pages[presti.file].spells.find((s) => s.team === 'OKC')
  const gva = Math.round(card.gm_value_added['0.05']).toLocaleString('en-US')
  assert.ok(r.text.includes(gva), `the profile does not quote his headline ${gva}`)
  assert.ok(/nba-gm-savant#g=/.test(r.text), 'no link to the page')
})

test('the leaders board is the index board, in order', async () => {
  const r = await call('nba_gm_leaders', { board: 'all', limit: 5 })
  const rows = r.structuredContent?.rows || r.structuredContent?.leaders || []
  const top = index.boards.all.slice(0, 5).map((x) => x.name)
  if (rows.length) assert.deepEqual(rows.map((x) => x.name), top)
  else for (const n of top) assert.ok(r.text.includes(n), `${n} missing from the leaders answer`)
})

test('decisions are read back from the file, both grades', async () => {
  const presti = index.people.find((p) => p.name === 'Sam Presti')
  const r = await call('nba_gm_decisions', { gm: 'Sam Presti', type: 'trade', limit: 5 })
  const rows = r.structuredContent?.decisions || r.structuredContent?.rows || []
  assert.ok(rows.length, 'no decisions came back')
  const byId = Object.fromEntries(pages[presti.file].decisions.map((d) => [d.id, d]))
  for (const d of rows) {
    const f = byId[d.decision_id]
    assert.ok(f, `decision ${d.decision_id} is not in his file`)
    assert.equal(d.at_time ?? null, f.at_time ?? null, `${d.decision_id}: at the time`)
    assert.equal(d.turned_out ?? null, f.turned_out ?? null, `${d.decision_id}: as it turned out`)
  }
})

test('search finds a GM by part of his name, and the asset tree answers', async () => {
  const s = await call('nba_search_gms', { query: 'presti' })
  assert.ok(s.text.includes('Sam Presti'))
  const t = await call('nba_gm_asset_tree', { gm: 'Sam Presti' })
  assert.ok(t.text.length > 200, 'the asset tree is empty')
})

// Nov 25, 2026: duplicate listings removed (the Perkins, Huff and Grimes trades) took six decision ids away. Each
// leads to the id now holding the same move (pipeline/basketball/gm/decision_ids_moved.json).
test('a decision id that moved leads to its new id: the index, the Data Room dictionary and the connector', async () => {
  const moved = index.meta.moved_ids
  assert.ok(moved && Object.keys(moved).length >= 6, 'the index has no moved ids')
  assert.deepEqual(readJson(path.join(GMS, 'data', 'dictionary.json.gz')).moved_ids.ids, moved, 'the Data Room dictionary and the index disagree')
  const dir = path.join(GMS, 'data', 'gm_decisions')
  const live = new Set(readdirSync(dir).filter((f) => f.endsWith('.json.gz')).flatMap((f) => readJson(path.join(dir, f)).rows.map((r) => r[0])))
  for (const [o, n] of Object.entries(moved)) {
    assert.ok(!live.has(o), `${o} moved but is a live decision id again`)
    assert.ok(live.has(n), `${o} moves to ${n}, which is not a decision`)
  }
  // an old id names its new one (the Grimes trade, Detroit's side, is not a big move: it has no tree to show)
  const r = await client.callTool({ name: 'nba_gm_asset_tree', arguments: { gm: 'Troy Weaver', move: '0c0c2239b27b43af' } })
  assert.ok(r.isError && r.content[0].text.includes('now eb4a7c78de92d8c7'), `an old id should name its new one: ${r.content?.[0]?.text}`)
  // an id that is not a move with a tree is an error, never another move's tree
  const bogus = await client.callTool({ name: 'nba_gm_asset_tree', arguments: { gm: 'Sam Presti', move: 'ffffffffffffffff' } })
  assert.ok(bogus.isError, 'an unknown id returned a tree')
  // a live id still answers with its own tree
  const first = pages[index.people.find((p) => p.name === 'Sam Presti').file].spells.flatMap((s) => s.big_moves).find((m) => m.tree)
  const t = await call('nba_gm_asset_tree', { gm: 'Sam Presti', move: first.id })
  assert.equal(t.structuredContent.move.decision_id, first.id)
  assert.equal(t.structuredContent.move.moved_from, undefined)
})

test('the conservation check\'s known gaps are published, each with its cause (shown on /control)', () => {
  const g = index.meta.known_gaps
  assert.ok(Array.isArray(g), 'no known_gaps list in the index (an empty list means every team-season balances)')
  // the list is exactly conserve.py's (out/conservation.json), never more or fewer
  const cons = path.join(ROOT, 'pipeline/basketball/gm/out/conservation.json')
  if (existsSync(cons)) assert.deepEqual(g.map((x) => `${x.team} ${x.season}`), JSON.parse(readFileSync(cons, 'utf8')).known.map((x) => `${x.team} ${x.season}`))
  for (const x of g) {
    assert.ok(/^[A-Z]{3}$/.test(x.team) && x.season > 1980, `a gap without its team-season: ${JSON.stringify(x)}`)
    assert.ok(typeof x.cause === 'string' && x.cause.length > 40, `${x.team} ${x.season}: no cause`)
    assert.ok(x.gap === null || Math.abs(x.gap - x.known_gap) <= 0.5, `${x.team} ${x.season} moved: ${x.known_gap} known, ${x.gap} now`)
  }
})

test('the cap outlook of a team with a salary to come says at least, quietly, and names whose it is on a tap', () => {
  const code = readFileSync(path.join(ROOT, 'public', 'gm-savant.html'), 'utf8')
  const src = /const LINES = \[\['cap'[\s\S]*?function bill\(rows\) \{[\s\S]*?\n\}\n/.exec(code)[0]
  const money = (v) => { assert.ok(Number.isFinite(v), `money(${v})`); return '$' + v / 1e6 }
  const tip = (t, inner, cls) => `<button class="tipb ${cls}" data-tip="${t}">${inner}</button>`
  const bill = new Function('esc', 'money', 'info', 'tip', 'cap1', `${src}; return bill`)((s) => String(s), money, () => '', tip, String)
  const lines = { status: 'set', cap: 165e6, tax: 200e6, first_apron: 210e6, second_apron: 222e6 }, base = { season: '2026-27', committed: 210e6, dead_money: 8e6, lines, note: 'a note' }
  // as contracts/gm_feed.py writes it: a team with a salary to come has no total, only what is on file
  const late = { ...base, incomplete: true, missing: [{ player: 'Kevin Porter Jr.', short: 'new deal, salary not yet reported' }], at_least: 218e6, total: null, total_with_options: null }
  const [, one, two] = bill([late, { ...base, season: '2027-28', total: 150e6, total_with_options: 153e6 }]).split('<div class="by">')
  assert.match(one, /data-tip="Kevin Porter Jr\.: new deal, salary not yet reported\."><i class="ring"><\/i>at least \$218/)
  assert.match(one, /at least \$53\.0M over/, 'over the cap by at least that much')
  assert.match(one, /at most \$4\.0M under/, 'under the second apron by at most that much')
  assert.match(two, /\$150 committed, \$3 more in options/)
  assert.match(two, /<b>\$15\.0M under<\/b>/)
  assert.ok(!/at least|at most/.test(two), 'a season with every salary on file is a plain figure')
  for (const m of (one + two).matchAll(/(?:width|left):([^%"]*)%/g)) assert.ok(Number(m[1]) >= 0 && Number(m[1]) <= 100, m[0])
  assert.ok(!/NaN|null|undefined/.test(one + two), one + two)
})

test('every Savant page carries the site menu, script and tag (B455: the GM page loaded the script and never placed the menu)', () => {
  const pages = readdirSync(path.join(ROOT, 'public')).filter((f) => f.endsWith('-savant.html'))
  assert.ok(pages.length >= 11, `only ${pages.length} Savant pages found`)
  for (const f of pages) {
    const html = readFileSync(path.join(ROOT, 'public', f), 'utf8')
    assert.match(html, /<script src="\/wce-nav\.js"/, `${f}: no menu script`)
    assert.match(html.slice(html.indexOf('<body')), /<wce-nav[ >]/, `${f}: no <wce-nav> on the page`)
  }
})
