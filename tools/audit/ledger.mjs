#!/usr/bin/env node
// tools/audit/ledger.mjs — the Stat Ledger (audit/ledger.json) is complete: every row has every field the
// ledger lists, and every check file a row names exists. Run in check:ledger.
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const L = JSON.parse(readFileSync(path.join(ROOT, 'audit/ledger.json'), 'utf8'))
const fields = Object.keys(L.fields)
const bad = []
const ids = new Set()
for (const [i, r] of L.rows.entries()) {
  const who = r.id || `row ${i}`
  if (ids.has(r.id)) bad.push(`${who}: id twice`)
  ids.add(r.id)
  for (const f of fields) {
    const v = r[f]
    if (v == null || (typeof v === 'string' && !v.trim()) || (Array.isArray(v) && !v.length)) bad.push(`${who}: no ${f}`)
  }
  for (const c of r.checks || []) if (!existsSync(path.join(ROOT, c))) bad.push(`${who}: check ${c} does not exist`)
}
for (const b of bad) console.log(`::error::Stat Ledger: ${b}`)
console.log(`${L.rows.length} ledger rows, ${bad.length} problems`)
process.exit(bad.length ? 1 : 0)
