// The predictions page (public/cbb-predictions.html) and the file it reads (public/cbb/predictions/now.json.gz).
//
//   node --test tools/cbb-predictions/check.mjs        (npm run check:cbb-predictions, after the ledger's own tests)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const html = readFileSync(path.join(ROOT, 'public/cbb-predictions.html'), 'utf8')
const D = JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public/cbb/predictions/now.json.gz'))))

test('the page script parses', () => {
  const code = html.slice(html.lastIndexOf('<script>') + 8, html.lastIndexOf('</script>'))
  assert.doesNotThrow(() => new Function(code))
})

test('every game and every result has both its teams, and adds up', () => {
  for (const g of [...D.up, ...D.rec, ...(D.replay?.rec || [])]) for (const t of [g.h, g.a]) assert.ok(D.teams[t]?.s && D.teams[t].rk, `team ${t}`)
  for (const g of D.up) {
    assert.ok(Math.abs(g.hp - g.ap - g.m) < 0.11, `${g.gid}: ${g.hp} - ${g.ap} is not ${g.m}`)
    assert.ok(g.w >= 0 && g.w <= 100 && (g.m === 0 || g.w === 50 || g.w > 50 === g.m > 0), `${g.gid}: ${g.w}% for a margin of ${g.m}`)
    assert.ok(g.n ? g.hc === 0 : g.hc > 0, `${g.gid}: home court ${g.hc}`)
  }
  for (const t of Object.values(D.teams)) assert.ok([t.rk, t.o, t.d].every((r) => r >= 1 && r <= D.n_teams), t.s)
})

test('a replayed game is never shown as part of the record', () => {
  assert.ok(html.includes('They are not part of the record.'))
  assert.ok(html.includes("board($('locked'),S,D.rec,'lk','locked')") && html.includes("board($('rp'),R.score,R.rec,'rp','replayed')"))
  if (D.score.n) assert.ok(D.score.n <= D.score.locked, 'more games graded than were ever locked')
})
