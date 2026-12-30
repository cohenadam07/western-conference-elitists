// The betting markets' title chances beside ours (contract_value/market.py, market.json): worked by hand, worked out twice, and
// what happens on a bad night. No network: the feed's answers here are made up.
//   node --test tools/savant-paid/market.mjs        (part of npm run check:savant-paid)

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readFileSync, readdirSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), CV = path.join(ROOT, 'pipeline/basketball/contract_value')
const text = (...p) => readFileSync(path.join(ROOT, ...p), 'utf8')
await import('../../public/savant-paid.js')
const SP = globalThis.SavantPaid

/* Runs python with market.py loaded, its output file in a folder of its own, and `board(...)` to make up a book's answer. */
function py(code, env = {}) {
  const dir = mkdtempSync(path.join(tmpdir(), 'market-'))
  const r = spawnSync('python3', ['-c', `import sys, os, json, datetime as dt
sys.path.insert(0, ${JSON.stringify(CV)})
import market as M
M.OUT = ${JSON.stringify(path.join(dir, 'market.json'))}
NOW = dt.datetime(2026, 12, 27, 12, tzinfo=dt.timezone.utc)
ALL = {v: k for k, v in M.NAMES.items()}
def board(key, spurs, rest, seen='2026-12-27T11:00:00Z', less=0, **extra):
    names = [n for t, n in sorted(ALL.items()) if t != 'SAS'][less:]
    return {'key': key, 'title': key.upper(), 'markets': [{'key': 'outrights', 'last_update': seen, 'outcomes': [{'name': 'San Antonio Spurs', 'price': spurs}] + [{'name': n, 'price': extra.get(M.NAMES[n], rest)} for n in names]}]}
def ev(*b): return [{'id': 'x', 'bookmakers': list(b)}]
def fails(*b):
    try: return M.read(ev(*b), NOW)
    except ValueError as e: return str(e)
${code}`], { encoding: 'utf8', env: { ...process.env, ODDS_API_KEY: '', RUNNER_TEMP: '', ...env } })
  assert.equal(r.status, 0, r.stderr)
  return r.stdout.trim().split('\n')
}

test('by hand: two books, the cut taken out, the middle of the two, and a stale third left out', () => {
  // DraftKings: 1/2.5 = .4, and 29 teams at 36.25 are .8 between them, 1.2 in all: a third. FanDuel: 1/4 = .25 and 29 at 29 are 1: .25/1.25 = a fifth. The middle is .26667
  const [a, b, c] = py(`
good = (board('draftkings', 2.5, 36.25), board('fanduel', 4.0, 29.0), board('betmgm', 1.5, 90.0, seen='2026-12-25T11:00:00Z'), board('bovada', 1.5, 90.0))
t, books = M.read(ev(*good), NOW)
print(json.dumps([t['SAS'], t['BOS'], len(t), round(sum(t.values()), 3), books]))
M.again(ev(*good), NOW, t); print('same')
try: M.again(ev(*good), NOW, {**t, 'SAS': .27})
except ValueError as e: print(e)`)
  assert.deepEqual(JSON.parse(a), [0.26667, 0.02529, 30, 1, ['DRAFTKINGS', 'FANDUEL']])
  assert.equal(b, 'same'); assert.match(c, /^the second calculation differs: SAS 0\.27 against 0\.2666/)
})

test('one book far from the others does not move the middle, and a team a book leaves out has none of its chance', () => {
  const [a] = py(`
t, _ = M.read(ev(board('draftkings', 3.5, 32.0), board('fanduel', 3.5, 32.0), board('betmgm', 3.5, 32.0, BOS=3.6), board('betrivers', 3.5, 32.0, less=3)), NOW)
one, _ = M.read(ev(board('draftkings', 3.5, 32.0), board('fanduel', 3.5, 32.0)), NOW)
M.again(ev(board('draftkings', 3.5, 32.0), board('fanduel', 3.5, 32.0), board('betmgm', 3.5, 32.0, BOS=3.6), board('betrivers', 3.5, 32.0, less=3)), NOW, t)
print(json.dumps([t['BOS'] - one['BOS'], t['ATL'] - one['ATL']]))`)
  for (const d of JSON.parse(a)) assert.ok(Math.abs(d) < 0.003, a)
})

test('a board that is not one is refused: one book, half the league, an unknown team, a price that cannot be', () => {
  const r = py(`
g = board('draftkings', 2.5, 36.25)
print(fails(g)); print(fails(g, board('fanduel', 4.0, 29.0, less=6))); print(fails(g, board('fanduel', 4.0, 400.0)))
bad = board('fanduel', 4.0, 29.0); bad['markets'][0]['outcomes'][3]['name'] = 'Seattle SuperSonics'; print(fails(g, bad))
print(fails(g, board('fanduel', 4.0, 29.0, MIA=1.0))); print(M.read.__name__ and fails())`)
  assert.match(r[0], /^1 usable sportsbooks$/); assert.match(r[1], /^1 usable.*FANDUEL \(24 teams/); assert.match(r[2], /^1 usable.*FANDUEL \(30 teams, 0\.32/)
  assert.match(r[3], /Seattle SuperSonics/); assert.match(r[4], /Miami Heat twice, or at 1\.0/); assert.equal(r[5], '0 usable sportsbooks')
})

test('night by night: one request a day, a bad night keeps the last board, two raise the alarm, and the key is never printed', () => {
  const temp = mkdtempSync(path.join(tmpdir(), 'run-'))
  const r = py(`
calls = []
def good(key): calls.append(key); return ev(board('draftkings', 2.5, 36.25), board('fanduel', 4.0, 29.0))
def bad(key): calls.append(key); raise OSError('403 for SECRET')
day = lambda n: NOW + dt.timedelta(days=n)
def fresh(n):
    e = ev(board('draftkings', 2.5, 36.25, seen=day(n).isoformat()), board('fanduel', 4.0, 29.0, seen=day(n).isoformat())); return lambda key: e
print(M.tonight('2026-27', good, NOW, ''), os.path.exists(M.OUT), len(calls))
print(M.tonight('2026-27', good, NOW, 'SECRET'), M.last()['day'], M.last()['teams']['SAS'], sorted(M.last()), len(calls))
print(M.tonight('2026-27', bad, NOW, 'SECRET'), len(calls))
print(M.tonight('2026-27', bad, day(1), 'SECRET'), M.last()['day'])
print(M.tonight('2026-27', bad, day(2), 'SECRET'), M.last()['day'])
print(M.tonight('2026-27', good, day(2), ''))
print(M.tonight('2026-27', good, day(2), 'SECRET'))
print(M.tonight('2026-27', fresh(3), day(3), 'SECRET'), M.last()['day'])
n = len(calls); os.environ['RUNNER_TEMP'] = ${JSON.stringify(temp)}
print(M.tonight('2026-27', bad, day(9), 'SECRET'), M.tonight('2026-27', bad, day(9), 'SECRET'), len(calls) - n)`)
  const said = r.filter((x) => !x.startsWith('::')), all = r.join('\n')
  assert.ok(!all.includes('SECRET'), all)
  assert.deepEqual(said, ['None False 0', "None 2026-12-27 0.26667 ['books', 'day', 'season', 'source', 'teams', 'url'] 1", 'None 1', 'None 2026-12-27', 'OSError: 403 for (key) 2026-12-27',
    'ValueError: no ODDS_API_KEY', 'ValueError: 0 usable sportsbooks: left out DRAFTKINGS (30 teams, 1.20, Dec 27), FANDUEL (30 teams, 1.25, Dec 27)', 'None 2026-12-30', 'OSError: 403 for (key) OSError: 403 for (key) 1'])
})

test('the page shows it for three days, for this season, for a team that has one', () => {
  const M = { season: '2026-27', day: '2026-12-27', source: 'The Odds API', url: 'u', books: ['A', 'B'], teams: { SAS: 0.25, UTA: 0 } }, at = (d) => Date.parse(d)
  assert.deepEqual(SP.marketOdds(M, 'SAS', '2026-27', at('2026-12-27T18:00:00Z')), { odds: 0.25, day: '2026-12-27', books: ['A', 'B'], source: 'The Odds API', url: 'u' })
  assert.equal(SP.marketOdds(M, 'UTA', '2026-27', at('2026-12-30T23:59:00Z')).odds, 0)
  for (const [m, t, s, d] of [[M, 'SAS', '2026-27', '2026-12-31T00:00:00Z'], [M, 'SAS', '2027-28', '2026-12-27T18:00:00Z'], [M, 'XXX', '2026-27', '2026-12-27T18:00:00Z'], [null, 'SAS', '2026-27', '2026-12-27T18:00:00Z'], [{ season: '2026-27' }, 'SAS', '2026-27', '2026-12-27T18:00:00Z']]) assert.equal(SP.marketOdds(m, t, s, at(d)), null)
})

test('the title chance shown first: halfway between ours and the markets, by hand, and ours alone without a board to trust', () => {
  const M = { season: '2026-27', day: '2026-12-27', source: 'The Odds API', url: 'u', books: ['A', 'B'], teams: { BOS: 0.11, UTA: 0 } }, at = (d) => Date.parse(d), noon = at('2026-12-27T12:00:00Z')
  const n = SP.titleNow(0.202, M, 'BOS', '2026-27', noon)
  assert.ok(Math.abs(n.odds - 0.156) < 1e-12); assert.equal(n.ours, 0.202); assert.deepEqual(n.market, SP.marketOdds(M, 'BOS', '2026-27', noon))
  assert.equal(SP.titleNow(0.001, M, 'UTA', '2026-27', noon).odds, 0.0005)
  for (const [m, t, s, d] of [[M, 'BOS', '2026-27', '2026-12-31T00:00:00Z'], [M, 'BOS', '2027-28', '2026-12-27T12:00:00Z'], [M, 'XXX', '2026-27', '2026-12-27T12:00:00Z'], [null, 'BOS', '2026-27', '2026-12-27T12:00:00Z']]) assert.deepEqual(SP.titleNow(0.202, m, t, s, at(d)), { odds: 0.202, ours: 0.202, market: null })
})

test('the markets are in that one number and nothing else: no pipeline, worth, grade, Lab or connector file reads them', () => {
  for (const f of readdirSync(CV).filter((x) => x.endsWith('.py') && !['market.py', 'gate.py'].includes(x))) assert.ok(!/market\.json|import market\b/.test(readFileSync(path.join(CV, f), 'utf8')), f)
  const math = text('public', 'savant-paid.js'), tab = text('public', 'savant-paid-tab.js')
  assert.equal(math.match(/marketOdds\b/g).length, 4, 'the reader, its export, and titleNow'); assert.equal(math.match(/titleNow\b/g).length, 4, 'named in the reader’s note, written once, exported, and called by nothing here')
  assert.equal(tab.match(/SP\.titleNow\(/g).length, 2, 'the headline and the same number in the full math'); assert.ok(!/marketOdds/.test(tab))
  for (const f of ['api/_value.js', 'scripts/lib/savant-api-contract.mjs', 'scripts/lib/lab-contracts.mjs']) assert.ok(!/market\.json|titleNow|marketOdds/.test(text(...f.split('/'))), f)
  // one alarm of its own, after ours, and the bot commits the file when there is one
  const gate = text('pipeline', 'basketball', 'contract_value', 'gate.py'), sh = text('pipeline', 'basketball', 'cloud_run.sh'), yml = text('.github', 'workflows', 'basketball-savant-cloud.yml')
  assert.match(gate, /a, b, c = run\(\), run_deals\(\), run_own\(\)[^\n]*\n    run_market\(\)\n    sys\.exit\(a or b or c\)/)
  assert.match(sh, /ls public\/contract-value\/market\.json/); assert.match(yml, /ODDS_API_KEY: \$\{\{ secrets\.ODDS_API_KEY \}\}/)
})

test('the board on the page now, when there is one: thirty teams, 100%, two books or more', (t) => {
  const f = path.join(ROOT, 'public/contract-value/market.json'); if (!existsSync(f)) return t.skip('no board yet')
  const M = JSON.parse(readFileSync(f, 'utf8')), v = Object.values(M.teams)
  assert.equal(v.length, 30); assert.ok(Math.abs(v.reduce((a, b) => a + b, 0) - 1) < 0.001 && v.every((x) => x >= 0 && x < 0.95) && M.books.length >= 2)
  assert.ok(!/"price"|"outcomes"/.test(JSON.stringify(M)), 'no book’s own prices')
})
