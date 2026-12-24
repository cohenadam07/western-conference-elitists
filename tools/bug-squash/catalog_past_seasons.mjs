// B509: a college refresh corrects the Data Room catalog's row count for a finished season that was rebuilt.
// Runs the catalog line of pipeline/college/cloud_run.sh itself, on a small copy of the site.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { gunzipSync, gzipSync } from 'node:zlib'
import os from 'node:os'
import path from 'node:path'

const ROOT = path.join(import.meta.dirname, '..', '..')
const SH = readFileSync(path.join(ROOT, 'pipeline/college/cloud_run.sh'), 'utf8')

test('a college refresh rescans finished seasons, and leaves the other sports alone', () => {
  const cmd = SH.match(/^.*pipeline\/dataroom\/catalog\.py cbb.*\\\n.*$/m)
  assert.ok(cmd, 'the refresh no longer writes the catalog')
  const d = mkdtempSync(path.join(os.tmpdir(), 'wce-catalog-'))
  try {
    const put = (p, v) => { const f = path.join(d, p); mkdirSync(path.dirname(f), { recursive: true }); writeFileSync(f, gzipSync(JSON.stringify(v))) }
    cpSync(path.join(ROOT, 'pipeline/dataroom/catalog.py'), path.join(d, 'pipeline/dataroom/catalog.py'), { recursive: true })
    cpSync(path.join(ROOT, 'pipeline/dataroom/common.py'), path.join(d, 'pipeline/dataroom/common.py'), { recursive: true })
    put('public/dataroom/dictionary.json.gz', { sports: {} })
    put('public/cbb/index.json.gz', { seasons: [{ season: '2024-25', through: '2025-04-07' }, { season: '2026-27', through: '2026-12-23' }] })
    put('public/cbb/games/2024-25.json.gz', { cols: ['gid', 'date'], rows: [[1, '2025-01-01'], [2, '2025-01-02'], [3, '2025-04-07']] })
    put('public/cbb/games/2026-27.json.gz', { cols: ['gid', 'date'], rows: [[9, '2026-12-23']] })
    put('public/cbcs/data/games/2024-25.json.gz', { columns: ['gid', 'date'], rows: [[1, '2025-01-01'], [2, '2025-01-02']] })
    const nfl = { plays: { row: 'play', seasons: { 2024: { rows: 7, through: '2025-02-09' } } } }
    put('public/dataroom/catalog.json.gz', { schema: 1, assets: '', sports: { nfl, cbb: {
      games: { seasons: { '2024-25': { rows: 1, through: '2025-01-01' }, '2026-27': { rows: 0, through: null } } },
      coaching_games: { seasons: { '2024-25': { rows: 1, through: '2025-01-01' } } } } } })
    const r = spawnSync('bash', ['-c', `S=2026-27\n${cmd[0]}`], { cwd: d, encoding: 'utf8' })
    assert.equal(r.status, 0, r.stderr); assert.doesNotMatch(r.stdout, /::warning::/)
    const { sports } = JSON.parse(gunzipSync(readFileSync(path.join(d, 'public/dataroom/catalog.json.gz'))))
    assert.deepEqual(sports.cbb.games.seasons, { '2024-25': { rows: 3, through: '2025-04-07' }, '2026-27': { rows: 1, through: '2026-12-23' } })
    assert.equal(sports.cbb.coaching_games.seasons['2024-25'].rows, 2)
    assert.deepEqual(sports.nfl, nfl)
  } finally { rmSync(d, { recursive: true, force: true }) }
})
