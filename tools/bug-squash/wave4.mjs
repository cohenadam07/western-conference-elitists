// Checks for the Dec 8 2026 bug squash, wave 4, on the JavaScript side: NBA GM Savant's page (page/app.js) and
// connector (api/_gm.js). Each fails on the bug it is named for. Offline: made-up rows, plus the built files when
// GM_BUILD names a build's root (its public/gms).
//
//   node --test tools/bug-squash/wave4.mjs
//   GM_BUILD=/path/to/build node --test tools/bug-squash/wave4.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, existsSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import path from 'node:path'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const APP = readFileSync(process.env.GM_APP || path.join(ROOT, 'pipeline/basketball/gm/page/app.js'), 'utf8')   // GM_APP: another page source, to see a check fail on it

// one function of the page, lifted out with the helpers it calls stubbed (the page itself needs a browser)
function pageFn(name, stubs) {
  const start = APP.indexOf(`function ${name}(`)
  assert.ok(start >= 0, `page/app.js has no ${name}()`)
  const end = APP.indexOf('\n}\n', start)
  return new Function(...Object.keys(stubs), `${APP.slice(start, end + 2)}; return ${name};`)(...Object.values(stubs))
}
const esc = (s) => String(s)
const info = () => ''
const boardNote = pageFn('boardNote', { esc, info, sgn: (v) => (v >= 0 ? '+' : '') + v })

test('B36: a pick past the board reads "not on the board", never "No. null"', () => {
  const off = { best_available: 'Bol Bol', best_available_rank: 12, consensus_rank: null, easy_pick: false }
  assert.doesNotMatch(boardNote(off), /null|undefined/)
  assert.match(boardNote(off), /consensus not on the board; the best available was Bol Bol \(No\. 12\)/)
  assert.match(boardNote({ best_available: 'X', best_available_rank: null, consensus_rank: 3, easy_pick: false }), /consensus No\. 3; .*\(not on the board\)/)
  assert.match(boardNote({ best_available: 'X', best_available_rank: 3, consensus_rank: 3, easy_pick: true }), /\(No\. 3 on the board\)/)
  assert.match(boardNote({ grade_label: 'graded against the slot', turned_out_field: 289, field_basis: 'the next on the consensus board', field: ['DeAndre Jordan', 'Nicolas Batum'] }),
    /graded against the slot .*\+289 against the average of the next five \(the next on the consensus board: DeAndre Jordan, Nicolas Batum\)/)
})

test('B38: the leaders table lists spells under two finished seasons apart, with no percentile', () => {
  const rows = pageFn('unrankedRows', {
    IDX: { unranked: [{ file: 'a', name: 'Austin Ainge', team: 'UTA', team_name: 'Utah Jazz', start: '2025-06-01', end: null, active: true, rank_note: 'too early to rank', gva: 12.4 },
      { file: 'b', name: 'Old Hand', team: 'SAC', team_name: 'Kings', start: '1990-07-01', end: '1991-03-01', active: false, rank_note: 'too short to rank', gva: -3 }] },
    esc, gmLink: (f, n) => n, sgn: (v) => (v >= 0 ? '+' : '') + v, span: (r) => r.start.slice(0, 4),
  })
  assert.match(rows('active'), /Austin Ainge/)
  assert.match(rows('active'), /too early to rank/)
  assert.doesNotMatch(rows('active'), /Old Hand/)                // the active view: still in office only
  assert.match(rows('all'), /Old Hand.*too short to rank/s)
  assert.doesNotMatch(rows('all'), /pchip|percentile/i)
})

const BUILD = process.env.GM_BUILD
const PUB = BUILD && path.join(BUILD, 'public/gms')
const load = (f) => JSON.parse(gunzipSync(readFileSync(f)).toString('utf8'))

test('B36, built files: no draft row on the page renders "null" in its board note', { skip: !(PUB && existsSync(PUB)) && 'set GM_BUILD to a build' }, () => {
  let n = 0
  const bad = []
  for (const f of readdirSync(path.join(PUB, 'g')).filter((x) => x.endsWith('.json.gz'))) {
    for (const d of load(path.join(PUB, 'g', f)).decisions || []) {
      if (d.type !== 'draft' || d.best_available == null) continue
      n++
      if (/null|undefined/.test(boardNote(d))) bad.push(`${f} ${d.label}`)
    }
  }
  assert.ok(n > 1000, `only ${n} draft rows`)
  assert.deepEqual(bad.slice(0, 3), [])
})
