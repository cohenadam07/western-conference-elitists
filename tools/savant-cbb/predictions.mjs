// CBB Savant's Predictions tab (page-src/05c-predictions.js) and the file it reads (public/cbb/predictions/now.json.gz).
//
//   node --test tools/savant-cbb/predictions.mjs        (npm run check:cbb-predictions, after the ledger's own tests)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const src = readFileSync(path.join(HERE, 'page-src/05c-predictions.js'), 'utf8')
const page = readFileSync(path.join(HERE, '../../public/college-basketball-savant.html'), 'utf8')
const D = JSON.parse(gunzipSync(readFileSync(path.join(HERE, '../../public/cbb/predictions/now.json.gz'))))

// the tab's own functions, with the page helpers they call
const P = (doc) =>
  new Function('document', 'esc', 'hex', 'teamLink', 'PDdoc', `var pending=[];${src};PD=PDdoc;return {pWhy,pCard,pScore,pBy,pScoreboard}`)(
    { addEventListener() {} }, (s) => String(s ?? ''), (h) => [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)), (id) => doc.teams[id].s, doc)

test('the tab is on the page: nav, route, script', () => {
  for (const s of ['href="#predictions" data-k="predictions"', 'p=vPredictions(', 'function vPredictions(sub)']) assert.ok(page.includes(s), s)
})

test('every game and every result has both its teams, and adds up', () => {
  for (const g of [...D.up, ...D.rec, ...(D.replay?.rec || [])]) for (const t of [g.h, g.a]) assert.ok(D.teams[t]?.s && D.teams[t].rk, `team ${t}`)
  for (const g of D.up) {
    assert.ok(Math.abs(g.hp - g.ap - g.m) < 0.11, `${g.gid}: ${g.hp} - ${g.ap} is not ${g.m}`)
    assert.ok(g.w >= 0 && g.w <= 100 && (g.m === 0 || g.w === 50 || g.w > 50 === g.m > 0), `${g.gid}: ${g.w}% for a margin of ${g.m}`)
    assert.ok(g.n ? g.hc === 0 : g.hc > 0 && g.hc < 10, `${g.gid}: home court ${g.hc}`)
    assert.ok(g.sd > 9 && g.sd < 14, `${g.gid}: a typical miss of ${g.sd}`)
  }
  for (const t of Object.values(D.teams)) assert.ok([t.rk, t.o, t.d].every((r) => r >= 1 && r <= D.n_teams), t.s)
})

test('the reasons a reader sees add up to the margin a reader sees', () => {
  const { pWhy } = P(D)
  for (const g of D.up) {
    const signed = (v) => (v === 'Even' || v === 'Neutral floor' ? 0 : (v.startsWith(D.teams[g.h].s + ' by ') ? 1 : -1) * Number(v.split(' by ').pop()))
    const dd = [...pWhy(g).split('</dl>')[0].matchAll(/<dd[^>]*>(.*?)<\/dd>/g)].map((x) => signed(x[1]))
    const total = dd.pop()
    assert.ok(Math.abs(dd.reduce((a, b) => a + b, 0) - total) < 0.06, `${g.gid}: ${dd} is not ${total}`)
  }
})

test('the shown score has the shown winner, and is never a tie', () => {
  const { pScore } = P(D)
  for (const g of [...D.up, { m: 0.2, hp: 70.1, ap: 69.9 }, { m: -0.2, hp: 69.9, ap: 70.1 }]) {
    const [h, a] = pScore(g)
    assert.ok(h !== a && (g.m === 0 || h > a === g.m > 0), JSON.stringify([g.m, h, a]))
  }
})

test('a replayed game is never shown as part of the record', () => {
  assert.ok(src.includes('They are not part of the record.'))
  assert.ok(src.includes("pBoard({score:S,rec:PD.rec},'lk','locked')") && src.includes("pBoard(R,'rp','replayed')"))
  if (D.score.n) assert.ok(D.score.n <= D.score.locked, 'more games graded than were ever locked')
})
