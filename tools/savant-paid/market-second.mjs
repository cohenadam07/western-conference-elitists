// The betting markets' title chances, worked out a second time from the feed's answer (contract_value/market.py runs this on
// each night's board before it is written). Other code, other order: every book's prices are put on a common scale by finding
// the payout at which a dollar spread over the whole board breaks even, and the middle is taken from a sorted list.
//   echo '{"events": [...], "now": "2026-12-27T12:00:00+00:00"}' | node tools/savant-paid/market-second.mjs

import { readFileSync } from 'node:fs'

const CODE = { Hawks: 'ATL', Celtics: 'BOS', Nets: 'BKN', Hornets: 'CHA', Bulls: 'CHI', Cavaliers: 'CLE', Mavericks: 'DAL', Nuggets: 'DEN', Pistons: 'DET', Warriors: 'GSW', Rockets: 'HOU', Pacers: 'IND', Clippers: 'LAC', Lakers: 'LAL', Grizzlies: 'MEM', Heat: 'MIA', Bucks: 'MIL', Timberwolves: 'MIN', Pelicans: 'NOP', Knicks: 'NYK', Thunder: 'OKC', Magic: 'ORL', '76ers': 'PHI', Suns: 'PHX', Blazers: 'POR', Kings: 'SAC', Spurs: 'SAS', Raptors: 'TOR', Jazz: 'UTA', Wizards: 'WAS' }
const { events, now } = JSON.parse(readFileSync(0, 'utf8')), DAY = 864e5
const boards = []
for (const book of events.flatMap((e) => e.bookmakers || [])) {
  if (!/^(draftkings|fanduel|betmgm|betrivers)$/.test(book.key)) continue
  for (const m of book.markets.filter((x) => x.key === 'outrights')) {
    const cost = m.outcomes.reduce((s, o) => s + 100 / o.price, 0)      // to win 100 whoever wins it
    if (Date.parse(now) - Date.parse(m.last_update || book.last_update) > DAY || m.outcomes.length < 25 || cost <= 100 || cost >= 160) continue
    boards.push(new Map(m.outcomes.map((o) => [CODE[o.name.split(' ').at(-1)], 100 / (o.price * cost)])))
  }
}
const middle = (a) => { a.sort((x, y) => x - y); const h = a.length / 2; return Number.isInteger(h) ? (a[h - 1] + a[h]) / 2 : a[Math.floor(h)] }
const mid = Object.values(CODE).map((t) => [t, middle(boards.map((b) => b.get(t) ?? 0))]), all = mid.reduce((s, x) => s + x[1], 0)
console.log(JSON.stringify(Object.fromEntries(mid.map(([t, v]) => [t, v / all]))))
