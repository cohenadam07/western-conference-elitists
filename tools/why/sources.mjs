/* Where every number in public/wce-why.js comes from. tools/why/check.mjs reads this: a number in an entry that is not here
   fails, and so does one whose source no longer says it.

   from(file, text, was)   the file still has this exact text, and `was` rounds to the number on the card
   calc(fn)                worked out again from the site's own data; the result has to equal the number on the card
   say                     numbers that only illustrate ("+5 means..."), and claim nothing */
import { readFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import path from 'node:path'

const ROOT = path.resolve(import.meta.dirname, '../..')
const kept = {}
export const read = (f) => kept[f] ??= f.endsWith('.gz') ? gunzipSync(readFileSync(path.join(ROOT, f))).toString() : readFileSync(path.join(ROOT, f), 'utf8')
const json = (f) => kept['json ' + f] ??= JSON.parse(read(f))

const from = (file, text, was) => ({ file, text, was })
const calc = (fn) => ({ fn })
const all = (names, s) => Object.fromEntries(names.map((n) => [n, s]))
/* how much of a number to believe after n tries, when it settles at k */
const believe = (k, n) => Math.round(100 * n / (n + k()))

const RAPM = 'research/rapm/MODULE4-REPORT.md', NBA = 'public/basketball-savant.html', ADJ = 'pipeline/football/adjepa/README.md'
const FB = 'pipeline/football/README.md', CBB = 'COLLEGE-BASKETBALL-SAVANT.md', WHY = 'research/why-care/README.md', K = 'tools/savant-explainers/explainers.py'
const away = () => json('research/why-care/nba-absences.json'), drop = (i) => away().bins[i].drop.toFixed(1)
const rep = (...k) => Math.min(...k.map((x) => json('research/why-care/nfl-repeat.json').repeats[x].r))
const two = (x) => x.toFixed(2).replace(/^0/, '')
/* the "Settles around N" line under a stat on the NBA page */
const settles = (key) => calc(() => read(NBA).match(new RegExp(`^\\s*"?${key}"?:\\s?\\{.*?"sample": "Settles around ([\\d,]+)`, 'm'))[1])
const nbaK = (key) => key === 'tp3' ? +read(K).match(/\btp3=(\d+)/)[1] : +settles(key).fn().replace(/,/g, '')
const cbbK = (key) => json('public/cbb/registry.json.gz').stats.find((s) => s.key === key).k
const striped = (key) => calc(() => read(NBA).match(new RegExp(`^\\s*"?${key}"?:\\s?\\{.*?Hatched under ([\\d,]+)`, 'm'))[1])

export const SOURCES = {
  'nba.rapm': {
    say: ['+5', '5', '100', '3'],
    '.096': from(RAPM, '| **0.096** | **0.096** | **21 of 21** |', .096), '.082': from(RAPM, '| Season RAPM (1st half) | 0.082 |', .082),
    '.081': from(RAPM, '| BPM (last season) | 0.081 |', .081), '.049': from(RAPM, '| Luck-adj on/off (1st half) | 0.049 |', .049),
    21: from(RAPM, '**21 of 21**', 21), ...all(['2005-06', '2025-26'], from(RAPM, 'Sample: 21 seasons (2005-06 to 2025-26)'))
  },
  'nba.rapm1': {
    say: ['3', '1'],
    2450: from(RAPM, 'Settle point: about 2,450 possessions', 2450), 35: from(RAPM, 'about 35 games of starter minutes', 35),
    '.51': from(RAPM, '| All | 5,023 | 0.51 | 0.33 |', .51), '.33': from(RAPM, '| All | 5,023 | 0.51 | 0.33 |', .33), 5023: from(RAPM, '| All | 5,023 |', 5023)
  },
  'nba.value': {
    say: ['+300', '300', '0', '2', '4', '6'],
    '1.3': calc(() => drop(1)), '2.5': calc(() => drop(2)), '3.7': calc(() => drop(3)), '6.7': calc(() => drop(4)),
    2920: calc(() => away().absences), 54: calc(() => away().bins[4].players), ...all(['1997-98', '2025-26'], from('research/why-care/nba-absences.json', '1997-98 to 2025-26')),
    '2.55': from(WHY, 'BPM 2.55,', 2.55), '2.77': from(WHY, 'Savant value 2.77,', 2.77)
  },
  'nba.onoff': {
    say: ['+6', '6', '100', '3'],
    '.096': from(RAPM, '| **0.096** | **0.096** |', .096), '.049': from(RAPM, '| Luck-adj on/off (1st half) | 0.049 |', .049)
  },
  'nba.shotq': {
    say: ['50', '55'],
    '2013-14': from(NBA, 'P(make) comes from our model of 2.7M shots, 2013-14 through 2025-26'),
    '2024-25': from(NBA, 'validated on a season it never saw: trained through 2024-25'), '2025-26': from(NBA, 'it scored 2025-26 better than a shot-zone table'),
    2: from(NBA, 'calibrated within 2 points in every decile', 2)
  },
  'nba.shotmk': {
    say: ['+5', '5', '100', '1200'],
    530: settles('shotmk'), 210: striped('shotmk'), 16: calc(() => believe(() => nbaK('shotmk'), 100)), 50: calc(() => believe(() => nbaK('shotmk'), 530)), 69: calc(() => believe(() => nbaK('shotmk'), 1200))
  },
  'nba.matchup': { say: ['8', '25'], 1500: settles('mtch'), 1700: settles('mtchc_score') },
  'nba.ddiff': { 2700: settles('ddiff') },
  'nba.hunted': {},
  'nba.syn': { say: ['50'] },
  'nba.wpa': { say: ['25', '+2'] },
  'nba.projections': {
    say: ['10'],
    ...all(['2.39', '2.52'], from(NBA, 'preseason points-per-game error 2.39 vs 2.52')), ...all(['1.90', '2.27'], from(NBA, 'after 10 games 1.90 vs 2.27')), 4191: from(NBA, 'Backtested on 4,191 player-seasons', 4191)
  },
  'nba.vers': { say: ['100', '0'], 1100: settles('vers') },
  'nba.settle': {
    say: ['25', '300'],
    133: calc(() => nbaK('tp3')), 16: calc(() => believe(() => nbaK('tp3'), 25)), 27: calc(() => believe(() => nbaK('tp3'), 50)), 50: calc(() => believe(() => nbaK('tp3'), 133)), 69: calc(() => believe(() => nbaK('tp3'), 300))
  },
  'nfl.adjqb': {
    say: ['+0.10', '1'],
    35: calc(() => Math.round(json('research/why-care/nfl-repeat.json').starters.qb_dropbacks_per_game)), '3.5': calc(() => (.1 * json('research/why-care/nfl-repeat.json').starters.qb_dropbacks_per_game).toFixed(1)),
    ...Object.fromEntries([['.31', .306], ['.23', .227], ['78', 78]].map(([n, was]) => [n, from(ADJ, '| Quarterbacks who changed teams, 100 dropbacks | 78 | .227 | .306 |', was)])),
    '.35': from(ADJ, '| Quarterbacks, 200 dropbacks both years | 344 | .352 | .345 |', .345)
  },
  'nfl.adjrb': { 9: from(ADJ, 'by 14% less than plain EPA for quarterbacks and 9% less for backs', 9) },
  'nfl.adjrec': { say: ['12', '1'], '.33': calc(() => two(rep('epasnx.WR'))), '.38': calc(() => two(rep('epasnx.TE'))) },
  'nfl.adjdef': {
    say: ['1'],
    '.43': calc(() => two(rep('rushepa.ED', 'rushepa.DI'))), '.33': calc(() => two(rep('rsepa.ED', 'rsepa.DI', 'rsepa.LB', 'rsepa.CB', 'rsepa.S'))), '.11': calc(() => two(rep('covepa.CB', 'covepa.S', 'covepa.LB'))),
    '.53': calc(() => two(rep('prsspass.ED', 'prsspass.DI'))), 2013: calc(() => json('research/why-care/nfl-repeat.json').seasons[0]), 2025: calc(() => json('research/why-care/nfl-repeat.json').seasons[1])
  },
  'nfl.adjkick': { say: ['30', '1'], '.13': calc(() => two(rep('pepax.P'))), '.10': calc(() => two(rep('fgpax.K'))) },
  'nfl.adjsched': {},
  'nfl.value': { 54: from(FB, '54% first or second team (38%)', 54), 38: from(FB, '54% first or second team (38%)', 38), ...all(['2018', '2024'], from(FB, 'team in 2018-2024 (the old method')) },
  'nfl.faced': {},
  'nfl.line': { say: ['50', '100'] },
  'nfl.settle': {
    300: from(FB, 'EPA per target needs about 300 targets', 300), 203: calc(() => json('research/why-care/nfl-repeat.json').starters.most_targets_in_a_season), 2013: calc(() => json('research/why-care/nfl-repeat.json').seasons[0])
  },
  'cbb.rating': {
    say: ['+8', '8', '100', '50'],
    '84.7': from(CBB, 'the better of two teams 84.7% of the time (points 79.5, last season\'s team 80.9)', 84.7), '79.5': from(CBB, '(points 79.5, last season\'s team 80.9)', 79.5), '80.9': from(CBB, '(points 79.5, last season\'s team 80.9)', 80.9),
    3190: from(CBB, 'Over 3,190 teams, 2017-18 to', 3190), '2017-18': from(CBB, 'Over 3,190 teams, 2017-18 to'), '2025-26': from(CBB, '2025-26, with weights from earlier seasons only'),
    10: from(CBB, '**Unsettled under 10 games**', 10)
  },
  'cbb.value': {
    say: ['100'],
    '5.9': from(WHY, '| Savant value | 5.88 |', 5.88), '6.7': [from(WHY, '| Points, opponent-adjusted | 6.66 |', 6.66), from(WHY, '| Points + rebounds + assists | 6.69 |', 6.69)], '7.5': from(WHY, '| Minutes only | 7.47 |', 7.47),
    '5.7': from(WHY, 'team rating alone, no players | 5.67 |', 5.67), 3541: from(WHY, '3,541 teams, 2016-17 to 2025-26', 3541), ...all(['2016-17', '2025-26'], from(WHY, '3,541 teams, 2016-17 to 2025-26')), 10: from(WHY, 'in all 10 seasons', 10)
  },
  'cbb.rapm': { say: ['+5', '5', '100'] },
  'cbb.box': { say: ['100', '1'], '.48': from(CBB, 'Year-to-year r .48.', .48) },
  'cbb.onoff': { say: ['+10', '10', '100'] },
  'cbb.shots': { 1: from(CBB, 'worst decile off by .011 on 2025-26', 1.1), '2025-26': from(CBB, 'worst decile off by .011 on 2025-26') },
  'cbb.faced': {},
  'cbb.settle': {
    say: ['100', '200'],
    355: calc(() => Math.round(cbbK('fg3'))), 12: calc(() => believe(() => cbbK('fg3'), 50)), 22: calc(() => believe(() => cbbK('fg3'), 100)), 36: calc(() => believe(() => cbbK('fg3'), 200)), 50: calc(() => believe(() => cbbK('fg3'), 355)), 6: calc(() => Math.round(cbbK('tpar')))
  },
  'cbb.predictions': {
    75: from(CBB, 'favorites said to win 55.0, 64.8, 74.8, 84.8 and 95.4% won 55.7, 64.7, 75.1,', 75.1),
    '11.19': from(CBB, '| 2025-26 | 5,752 | 12.12 | 11.36 | 11.19 | 11.17 |', 11.19), '11.17': from(CBB, '| 2025-26 | 5,752 | 12.12 | 11.36 | 11.19 | 11.17 |', 11.17), 4766: from(CBB, "On 2025-26's 4,766 games with a line", 4766),
    73: from(CBB, 'It picks the winner in 73.0% of games', 73), '2025-26': from(CBB, "On 2025-26's 4,766 games with a line"), 2026: from(CBB, '2026-27 through Dec 23')
  }
}

/* Claims with no number in them that still rest on something a source says. */
export const CLAIMS = {
  'nba.rapm': from(RAPM, "For a player moving teams, it doesn't beat Savant value. 3-year RAPM roughly ties it"),
  'nba.hunted': from(NBA, 'It is stable from season to season, but in our testing it does not predict better team defense'),
  'nfl.adjrec': from(ADJ, "**A receiver's quarterback is left in.** With him taken out, the number said less about the next season than plain EPA did"),
  'nfl.adjrb': from(ADJ, "A back's own part of his EPA is small, and one season of it is mostly noise"),
  'nfl.settle': from(FB, 'share settles in two games'),
  'cbb.rapm': from(CBB, 'held-out RMSE 83.239, raw on/off 83.309, box impact alone 83.360: **pass.**'),
  'cbb.box': from(CBB, 'R² .43 offense, .11 defense'),
  'cbb.predictions': from(CBB, '| 2026-27 through Dec 23 | 2,234 | 13.65 | 12.01 | 12.01 | 11.75 |')
}
