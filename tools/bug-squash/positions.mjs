// The position groups each Savant ranks in, read from its own newest season, and a finder for the lists of them that
// prose carries (B205). Used by b205_positions.mjs and tools/savant-mcp/skills.mjs.
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'

const load = (f) => JSON.parse(existsSync(f) ? readFileSync(f) : gunzipSync(readFileSync(`${f}.gz`)))
const uniq = (xs) => [...new Set(xs.filter(Boolean))].sort()

export function nbaGroups(root) {
  const { data } = load(path.join(root, 'public/savant-current.json'))
  return uniq(data[Object.keys(data).sort().pop()].players.map((p) => p.pos))
}
export function cbbGroups(root) {
  const dir = path.join(root, 'public/cbb/s')
  const f = readdirSync(dir).filter((x) => /^\d{4}-\d{2}\.json(\.gz)?$/.test(x)).sort().pop()
  const doc = load(path.join(dir, f.replace(/\.gz$/, ''))), k = doc.cols.indexOf('pos')
  if (k < 0) throw new Error(`${f} has no pos column`)
  return uniq(doc.players.map((p) => p[k]))
}

// "Guard, Wing, Big", "guards, wings or bigs", "Guard/Wing/Forward/Center": three or more groups in a row.
const ONE = '(?:guards?|wings?|forwards?|centers?|bigs?)'
const LIST = new RegExp(`\\b${ONE}(?:(?:,? (?:and|or) |, |/)${ONE}\\b){2,}`, 'gi')
export function positionLists(text) {
  // "guards, forwards and centers" with no wings is All-NBA's slots, not a Savant's groups
  return [...text.matchAll(LIST)].filter((m) => /wing/i.test(m[0])).map((m) => ({
    text: m[0], index: m.index,
    groups: uniq(m[0].match(new RegExp(ONE, 'gi')).map((w) => { const x = w.toLowerCase().replace(/s$/, ''); return x[0].toUpperCase() + x.slice(1) })),
  }))
}
