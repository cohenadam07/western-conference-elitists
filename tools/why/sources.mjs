/* Where every number in public/wce-why.js comes from. tools/why/check.mjs reads this: a number in an entry that is not here
   fails, and so does one whose source no longer says it.

   from(file, text, was)   the file still has this exact text, and `was` rounds to the number on the card
   near(fn)                rounds to the number on the card, out of a result saved in research/why-care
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
/* a number from one of our own saved results: the card may round it, never bend it */
const near = (fn) => ({ near: fn })
const calc = (fn) => ({ fn })
const all = (names, s) => Object.fromEntries(names.map((n) => [n, s]))
/* how much of a number to believe after n tries, when it settles at k */
const believe = (k, n) => Math.round(100 * n / (n + k()))

const RAPM = 'research/rapm/MODULE4-REPORT.md', NBA = 'public/basketball-savant.html', ADJ = 'pipeline/football/adjepa/README.md'
const FB = 'pipeline/football/README.md', CBB = 'COLLEGE-BASKETBALL-SAVANT.md', WHY = 'research/why-care/README.md', K = 'tools/savant-explainers/explainers.py'
const NEXT = (f) => `research/cbb-next/${f}/RESULTS.md`
const away = () => json('research/why-care/nba-absences.json'), drop = (i) => away().bins[i].drop.toFixed(1)
const rep = (...k) => Math.min(...k.map((x) => json('research/why-care/nfl-repeat.json').repeats[x].r))
const two = (x) => x.toFixed(2).replace(/^0/, '')
/* the "Settles around N" line under a stat on the NBA page */
const settles = (key) => calc(() => read(NBA).match(new RegExp(`^\\s*"?${key}"?:\\s?\\{.*?"sample": "Settles around ([\\d,]+)`, 'm'))[1])
const nbaK = (key) => key === 'tp3' ? +read(K).match(/\btp3=(\d+)/)[1] : +settles(key).fn().replace(/,/g, '')
const cbbK = (key) => json('public/cbb/registry.json.gz').stats.find((s) => s.key === key).k
const CFB = 'research/cfb/BACKTEST.md', CFBX = 'COLLEGE-FOOTBALL-SAVANT.md', INTL = 'INTERNATIONAL-SAVANT.md', COACH = 'pipeline/basketball/coaching/BUILD-NOTES.md'
const LEDGER = 'audit/ledger.json', FORE = 'public/contract-value/forecast.json', MODEL = 'public/contract-value/model.json'
const ODDS = 'pipeline/media/calibration.json'
const GMX = 'pipeline/basketball/gm/page/explainers.json'
/* how well a coach's season matches his next one, same team or new; .1511 below zero is shown as -.15 */
const again = (sport, key, where = 'same') => near(() => Math.abs(json('research/why-care/coach-repeat.json')[sport][key][where].r))
/* GM Savant's own tests, saved from its last full rebuild by tools/why/gm_savant.py */
const gm = () => json('research/why-care/gm-savant.json')
const pairsOf = (sport, key) => calc(() => json('research/why-care/coach-repeat.json')[sport][key].same.pairs)
const looks = () => json('research/playmaking/results.json')
const signal = (key) => near(() => json('research/why-care/draft-signals.json').signals[key].r)
const cfbK = (key) => json('public/cfb/registry.json.gz').stats.find((x) => x.key === key).k
const weeks8 = '| 8 | 4,211 | 0.484 | 0.538 | +0.054 |'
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
  'nba.looks': {
    say: ['70', '3', '10', '1'],
    '.48': near(() => looks().halves.good.r), '.49': near(() => looks().halves.look.r), '.30': near(() => looks().halves.gain.r),
    71: calc(() => looks().passers), 100: from('research/playmaking/measure.py', 'keep = n[n >= 100].index', 100), 85: near(() => looks().halves.good.settles),
    28: calc(() => +looks().through.slice(8)), 2026: calc(() => looks().through.slice(0, 4))
  },
  'nba.looksgain': {
    say: ['0.10', '1'],
    '.49': near(() => looks().halves.look.r), '.30': near(() => looks().halves.gain.r), 185: near(() => 5 * Math.round(looks().halves.gain.settles / 5))
  },
  'nba.looksopen': {
    say: ['50'],
    89: near(() => 100 * looks().open.set3), 26: near(() => 100 * looks().open.rim)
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
  // the Value tab (Value rows in audit/ledger.json; tools/savant-paid/check.mjs holds the files to what was tested)
  'nba.worth': {
    say: ['30', '40', '10'], 2: from(LEDGER, 'Went on to be worth less than their pay: 1.5% of heavily underpaid', 1.5), 17: from(LEDGER, '17% of underpaid', 17), 65: from(LEDGER, '65% of fair value', 65), 92: from(LEDGER, '92% of overpaid', 92), 97: from(LEDGER, '97% of heavily overpaid', 97),
    1101: calc(() => json(FORE).tested.span.all.contracts)
  },
  'nba.addpg': {
    say: ['+5', '100'], '2.7': near(() => json(MODEL).mix.tested.teams), '3.1': near(() => json(MODEL).mix.tested.alone), 16: calc(() => json(MODEL).mix.tested.better), 17: calc(() => json(MODEL).mix.tested.seasons)
  },
  'nba.titleodds': { say: ['12', '27', '15', '100'], ...all(['17', '21', '2005-06', '2025-26'], from(LEDGER, "17 of the 21 champions from 2005-06 to 2025-26 had one of that season's ten highest")) },
  'nba.homeodds': { say: ['16'], ...all(['20', '28', '10', '7', '8'], from('public/savant-paid-guide.js', 'In 20 past seasons, 28 games in, favorites won 10 titles where this said 7 or 8.')) },
  'nba.deal': {
    say: ['30', '8', '10', '100'], '2.8': near(() => json(FORE).tested.teams.miss), '2.9': near(() => json(FORE).tested.bpm.miss), '3.2': near(() => json(FORE).tested.savant.miss), 540: calc(() => json(FORE).tested.teams.teams),
    '2008-09': calc(() => json(FORE).tested.from), '2025-26': calc(() => json(FORE).tested.to)
  },
  'nba.dealedge': { say: ['58', '45', '13'], 1101: calc(() => json(FORE).tested.span.all.contracts) },
  'nba.per1m': { say: ['28', '36'] },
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
    ...Object.fromEntries([['133', 133], ['70', 70], ['226', 226], ['15', 15]].map(([n, w]) => [n, from(CBB, '133 of the 226 AP All-Americans of our 15 finished seasons, 2009-10 to 2025-26, are in its top 15 that year, against 70 for total points', w)])),
    ...all(['2009-10', '2025-26'], from(CBB, '133 of the 226 AP All-Americans of our 15 finished seasons, 2009-10 to 2025-26'))
  },
  'cbb.value_pos': {
    say: ['80'],
    ...Object.fromEntries([['128', 128], ['79', 79], ['226', 226], ['15', 15]].map(([n, w]) => [n, from(CBB, '128 of the 226 AP All-Americans of those 15 seasons are on our three teams, against 79 for total points', w)])),
    ...all(['2009-10', '2025-26'], from(CBB, '133 of the 226 AP All-Americans of our 15 finished seasons, 2009-10 to 2025-26'))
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
  'cbb.march': {
    say: ['60', '10'], 6: from(NEXT('march'), '| In the field | **+6% [3, 10]** |', 6), 28: from(NEXT('march'), '| +28% [25, 32] |', 28), 16: from(NEXT('march'), '| Sweet 16 | 0% [-2, 2] |'), 14: from(NEXT('march'), '14 tournaments'), 507: from(NEXT('march'), '507', 507),
    459: from(NEXT('march'), '**Wins above bubble 459 (90.5%', 459), 431: from(NEXT('march'), 'Our rating 431 (85%)', 431), 326: from(NEXT('march'), 'Raw wins 326 (64%)', 326), 29: from(NEXT('march'), '**Backtest from Dec 29, eight seasons')
  },
  'cbb.game': { say: ['+15', '15', '35', '1'], 100: from(NEXT('games'), 'about 1 in 100', 100), '.822': from(NEXT('games'), 'r **.822**', .822), '.788': from(NEXT('games'), 'Baseline .788', .788), 60824: from(NEXT('games'), '60,824 team-games', 60824) },
  'cbb.nba': {
    say: ['100'], ...Object.fromEntries([75, 88, 87].map((n) => [n, from(NEXT('future'), 'Plays: 206 at 75% or better, said 88%, 87% did', n)])), 1000: from(NEXT('future'), '655 with 1,000+'), 71: from(NEXT('future'), '| **This model, full season** | **71%**', 71), 66: from(NEXT('future'), '| **This model, at Christmas** | **66%**', 66),
    ...Object.fromEntries([58, 44, 31].map((n) => [n, from(NEXT('future'), '| Plain lists, full season | rating **58%** | recruits **44%** | points **31%** |', n)])), ...all(['2018', '2024'], from(NEXT('future'), 'each spring from 2018 to 2024')), '2009-10': calc(() => json('public/cbb/index.json.gz').seasons.map((s) => s.season || s).sort()[0])
  },
  'cbb.nextseason': { ...Object.fromEntries([['1.83', 1.83], ['1.95', 1.95], ['1.99', 1.99], ['17622', 17622]].map(([n, w]) => [n, from(NEXT('future'), '| Dec 23 | 17,622 | **1.83** | 1.95 | 1.99 |', w)])), '1.67': from(NEXT('future'), '| Season\'s end | 20,463 | **1.67** |', 1.67) },
  'cbb.translate': {
    say: ['18'], 294: from(NEXT('translate'), '294 men scored 15+ a game', 294), 15: from(NEXT('translate'), '294 men scored 15+ a game', 15), 14: from(NEXT('translate'), '42 (14%) scored 15+ there', 14),
    ...Object.fromEntries([['3.3', 3.278], ['4.0', 4.046], ['4.4', 4.382], ['4680', 4680]].map(([n, w]) => [n, from(NEXT('translate'), '| Dec 23 | 4,680 | 4.382 | 4.046 | 3.300 | **3.278** |', w)]))
  },
  'cbb.form': { say: ['2'], ...Object.fromEntries([['49.2', 49.2], ['34.1', 34.1], ['21.2', 21.2], ['34.4', 34.4]].map(([n, w]) => [n, from(NEXT('games'), '27.8%, then 49.2%, then **34.1%**. Coldest (506): 42.6%, then 21.2%, then **34.4%**', w)])) },
  'cbb.madeof': { say: ['+8', '8', '100'], 2: from(NEXT('teams'), 'within 2 points for 78%', 2), '13.8': from(NEXT('teams'), 'Zach Edey 2023-24 13.8', 13.8), '13.7': from(NEXT('teams'), 'Cameron Boozer 2025-26 13.7', 13.7), ...all(['2023-24', '2025-26'], from(NEXT('teams'), 'Zach Edey 2023-24 13.8 and Cameron Boozer 2025-26 13.7')) },
  'cbb.homecourt': { say: ['4'], '3.1': calc(() => json('public/cbb/next/home.json.gz').average.toFixed(1)), '1.1': from(NEXT('teams'), 'standard deviation **1.1**', 1.1) },
  'cbb.wins': {
    say: ['9', '10'], 100: from(NEXT('stakes'), '**58 of 58 = 100%**', 100), 63: from(NEXT('stakes'), '**56 of 89 = 63% [50, 73]**', 63), 58: from(NEXT('stakes'), '58 of 58', 58), 89: from(NEXT('stakes'), '56 of 89 = 63%', 89), 95: from(NEXT('stakes'), '**58 of 58 = 100%** | 95%', 95),
    29: from(NEXT('stakes'), 'from the morning of Dec 29'), 44: from(NEXT('stakes'), 'same total in earlier seasons: +44%', 44)
  },
  'cbb.stakes': { say: ['80', '61', '19', '1'], 50120: from(NEXT('stakes'), '50,120 past team games', 50120), '1.10': from(NEXT('stakes'), '1.10 for the field [.98, 1.22]', 1.10) },
  'cbb.winchance': { say: ['92', '100'], 2180: from(NEXT('flow'), '| ours, tested on 2,180 games of 2026-27 | .3248 |', 2180), '.325': from(NEXT('flow'), '| ours, tested on 2,180 games of 2026-27 | .3248 |', .3248), '.410': from(NEXT('flow'), '| score and clock only | .4101 | .1847 | .1150 |', .4101),
    15: from(NEXT('flow'), '15 and 16,', 15), 16: from(NEXT('flow'), '15 and 16,', 16), 85: from(NEXT('flow'), '85 and 83,', 85), 83: from(NEXT('flow'), '85 and 83,', 83) },
  'cbb.freshmen': { say: ['4', '172', '171', '1'], '.85': from(NEXT('classes'), 'top-100 recruits (790) | .44 | .85', .85), '.44': from(NEXT('classes'), 'top-100 recruits (790) | .44 | .85', .44), 100: from(NEXT('classes'), 'top-100 recruits (790)') },
  'cbb.improved': { say: ['+5', '5', '100'], 63: from(NEXT('classes'), '**63% (56 to 70)**', 63), 25: from(NEXT('classes'), 'the top 25s still had'), 8: from(NEXT('classes'), '**8 of 25 are in the final top 25', 8) },
  'cbb.portal': { say: ['+10', '10', '100'], 7494: from(NEXT('classes'), '7,494 moves', 7494), '.92': from(NEXT('classes'), 'average miss .92 against 1.04', .92), '1.04': from(NEXT('classes'), 'average miss .92 against 1.04', 1.04) },
  'cbb.real3': { say: ['57', '38', '100'], '1.8': from(NEXT('shooting'), '| Dec 23 | 14,210 | 7.4 | 4.9 | 2.5 | 2.3 | 2.3 | **1.8** |', 1.8), '7.4': from(NEXT('shooting'), '| Dec 23 | 14,210 | 7.4 |', 7.4),
    23: from(NEXT('shooting'), 'by Dec 23: 864 men'), 45: from(NEXT('shooting'), '45% or better on 30+ threes by Dec 23', 45), 30: from(NEXT('shooting'), 'on 30+ threes by Dec 23', 30), '48.5': from(NEXT('shooting'), '864 men at 48.5%', 48.5), '36.5': from(NEXT('shooting'), 'The rest of the way: 36.5%', 36.5) },
  'cbb.slow': { say: ['1', '0', '13'], 10: from(NEXT('matchups'), '| Centers, after Feb 1 | **-10.2%** |', 10.2), 12: from(NEXT('matchups'), '| Centers, expected | -12.4% |', 12.4), '.39': from(NEXT('matchups'), "| Guards' shots | .44 | .39 |", 0.39), '.23': from(NEXT('matchups'), "| Centers' shots | .26 | .23 |", 0.23), '.12': from(NEXT('matchups'), "| Centers' points | .13 | .12 |", 0.12), '.03': from(NEXT('matchups'), "| Centers' true shooting | .03 | .03 |", 0.03) },
  'cbb.beat': { say: ['0.5', '10.7', '1'], '+0.3': from(NEXT('matchups'), '| Men who beat their usual by 8 or more (4,355) | +9.7 | **+0.3** |', 0.3), '0.3': from(NEXT('matchups'), '| Men who beat their usual by 8 or more (4,355) | +9.7 | **+0.3** |', 0.3), 8: from(NEXT('matchups'), 'Men who beat their usual by 8 or more', 8), '9.7': near(() => json('research/cbb-next/matchups/beats.json').big.first), '0.2': near(() => json('research/cbb-next/matchups/beats.json').big.control.second), 4355: near(() => json('research/cbb-next/matchups/beats.json').big.men), 15: near(() => json('research/cbb-next/matchups/beats.json').seasons[2]) },
  'cbb.roster': { say: ['+15', '15', '100', '1'], '4.8': from(NEXT('roster'), '| **Roster builder** | **4.54** | **4.78** |', 4.78), '6.1': from(NEXT('roster'), '| That, pulled to the mean | 5.67 | 6.07 |', 6.07), 3573: from(NEXT('roster'), '3,573 team-seasons', 3573), 10: from(NEXT('roster'), 'better in 10 of 10 seasons', 10) },
  'cbb.predictions': {
    75: from(CBB, 'favorites said to win 55.0, 64.8, 74.8, 84.8 and 95.4% won 55.7, 64.7, 75.1,', 75.1),
    '11.19': from(CBB, '| 2025-26 | 5,752 | 12.12 | 11.36 | 11.19 | 11.17 |', 11.19), '11.17': from(CBB, '| 2025-26 | 5,752 | 12.12 | 11.36 | 11.19 | 11.17 |', 11.17), 4766: from(CBB, "On 2025-26's 4,766 games with a line", 4766),
    73: from(CBB, 'It picks the winner in 73.0% of games', 73), '2025-26': from(CBB, "On 2025-26's 4,766 games with a line"), 2026: from(CBB, '2026-27 through Dec 23')
  },
  'cfb.epa': {
    say: ['4', '15', '1'],
    '.41': from(CFB, '| Receiving EPA per team dropback | 2014-2025 | 4089 | 342 team dropbacks | 0.57 | 298 team dropbacks | 0.41 (2161) |', .41), '.37': from(CFB, '| EPA per dropback | 2014-2025 | 1242 | 299 dropbacks | 0.53 | 224 dropbacks | 0.37 (527) | 0.20 (71) |', .37),
    '.26': from(CFB, '| EPA per rush | 2014-2025 | 1734 | 127 rushes | 0.34 | 266 rushes | 0.26 (901) | 0.06 (78) |', .26), 2025: from(CFB, 'tested on 2025, which it never saw'), '0.13': from(CFB, 'the prediction is within 0.13 points of what actually happened', .13)
  },
  'cfb.tepa': { say: ['1'], '.54': from(CFB, weeks8, .538), '.48': from(CFB, weeks8, .484), 4211: from(CFB, weeks8, 4211) },
  'cfb.cpoe': { say: ['70', '+3', '3', '100'], 2: from(CFBX, 'out-of-fold log-loss 0.537 vs 0.632; largest decile gap 0.017', 1.7), 2025: from(CFBX, '2025 week 9 on: 391 of 396') },
  'cfb.yacoe': { '7.14': from(CFBX, 'RMSE 7.14 vs 7.27', 7.14), '7.27': from(CFBX, 'RMSE 7.14 vs 7.27', 7.27) },
  'cfb.tdoe': { say: ['+4', '100'], 1: from(CFBX, 'after it exact; largest decile gap under 0.01', 1), ...all(['2014', '2024'], from(CFBX, 'Expected TDs fit 2014-2024, calibrated on 2025')), 2025: from(CFBX, 'before the 2025 shift the models were within 1-5%') },
  'cfb.wpa': { say: ['40', '+1'], 3: from(CFB, 'Within 2.7 percentage points in every decile on 2025', 2.7), 2025: from(CFB, 'Within 2.7 percentage points in every decile on 2025') },
  'cfb.disrupt': { say: ['1', '0'], '.56': from(CFB, 'The count version is more reliable (0.56 against 0.46 for linemen)', .56), '.46': from(CFB, 'The count version is more reliable (0.56 against 0.46 for linemen)', .46) },
  'cfb.kicks': { say: ['25', '45'], 17: from(CFB, '| Field goals made over expected, per attempt | 2014-2025 | 977 | 17 attempts | 0.08 | 133 attempts |', 17), 133: from(CFB, '| 17 attempts | 0.08 | 133 attempts |', 133) },
  'cfb.fourth': { say: ['1'], ...all(['74', '2025'], from(CFBX, "recommendation on 74% of 2025's fourth downs")) },
  'cfb.proe': {},
  'cfb.value': { ...Object.fromEntries([['44', 44], ['71', 71], ['163', 163]].map(([n, w]) => [n, from(CFB, 'Overall 44% of 163 winners are on our first team, 71% on one of the three', w)])) },
  'cfb.heisman': { 10: from(CFB, 'The Heisman winner ranks first overall in four of ten seasons and in the top five in seven') },
  'cfb.power': {
    say: ['8', '1', '6', '3'],
    ...Object.fromEntries([['7511', 7511], ['12.90', 12.9], ['12.65', 12.65], ['12.34', 12.34]].map(([n, w]) => [n, from(CFB, '| **2016-2025** | 7511 | **12.90** | **12.65** | **12.34** |', w)])), ...all(['2016', '2025'], from(CFB, '| **2016-2025** | 7511 |')),
    '72.5': from(CFB, 'It picks the winner 72.5% of the time (FPI 72.5%, spread 73.3%)', 72.5)
  },
  'cfb.playoff': {
    say: ['100'],
    ...Object.fromEntries([['60', 60], ['70', 70], ['65', 65], ['72', 71.6]].map(([n, w]) => [n, from(CFB, '| (0.6, 0.7] | 229 | 65.0% | 71.6% | +6.6% |', w)])), ...all(['2016', '2025'], from(CFB, 'after every week of 2016–2025')),
    '0.8': from(CFB, 'The largest miss in any band is 6.6 points and the average, weighted by how many teams are in each band, is 0.8', .8)
  },
  'cfb.resume': { say: ['3', '100'] },
  'cfb.adjust': { say: ['1'], '.54': from(CFB, weeks8, .538), '.48': from(CFB, weeks8, .484), 4211: from(CFB, weeks8, 4211) },
  'cfb.faced': {},
  'cfb.settle': {
    say: ['100', '400'],
    224: calc(() => cfbK('qb_epa_db')), 18: calc(() => believe(() => cfbK('qb_epa_db'), 50)), 31: calc(() => believe(() => cfbK('qb_epa_db'), 100)), 50: calc(() => believe(() => cfbK('qb_epa_db'), 224)), 64: calc(() => believe(() => cfbK('qb_epa_db'), 400))
  },
  'intl.rapm': { say: ['+5', '5', '100'], '2026-27': from(INTL, 'Held-out 2026-27, MSE gap with its standard error (positive means RAPM is better)') },
  'intl.box': { 44: from(INTL, 'box impact R² offense 0.44, defense 0.16', 44), 16: from(INTL, 'box impact R² offense 0.44, defense 0.16', 16) },
  'intl.onoff': { say: ['+6', '6', '100', '1'], '.05': from(INTL, '| EuroLeague | 2,190 | 0.04 / 0.05 | beyond 10,000 | beyond 10,000 |', .05), 10: from(INTL, 'Last 10 games vs earlier, r', 10), 10000: from(INTL, 'settles beyond 10,000', 10000) },
  'intl.shotmk': { say: ['+5', '5', '100'], 1: from(INTL, 'Calibrated (worst decile 1.4 points at 6.25 m, 0.6 at 6.75 m)', 1.4) },
  'intl.faced': { 1635: from(INTL, 'wins 16 of 16 stats on 1,635 mover pairs', 1635), 16: from(INTL, 'wins 16 of 16 stats on 1,635 mover pairs', 16) },
  'intl.team': { say: ['+8', '8', '100'], ...Object.fromEntries([['69', 69], ['77', 77], ['9.19', 9.19], ['9.38', 9.38]].map(([n, w]) => [n, from(INTL, 'Beat net rating on held-out margin in 69 of 77 seasons (EuroLeague MAE 9.19 vs 9.38)', w)])) },
  'intl.settle': { 316: from(INTL, '| EuroLeague | 501 shooting chances | 316 3PA | 34 FTA |', 316), 34: from(INTL, '| EuroLeague | 501 shooting chances | 316 3PA | 34 FTA |', 34) },
  'bcs.talent': {
    say: ['55', '+5', '82', '1'],
    ...Object.fromEntries([['3.52', 3.52], ['718', 718]].map(([n, w]) => [n, from(COACH, '3.52 points of error, 718 team-seasons 2002-03 to 2025-26', w)])), ...all(['2002-03', '2025-26'], from(COACH, '718 team-seasons 2002-03 to 2025-26')),
    '3.94': from(COACH, "(0.6 × last season's net) scores 0.345 and 3.94", 3.94), '.04': again('nba', 'w_talent')
  },
  'bcs.market': { say: ['+5', '82'] },
  'bcs.net': { say: ['+5', '5', '100'] },
  'bcs.script': { say: ['1'], '.23': again('nba', 'chosen_dev') },
  'bcs.lineups': { say: ['1'], '.51': again('nba', 'overplay'), '.47': again('nba', 'closes_best'), '.24': again('nba', 'left_table'), '.15': again('nba', 'overplay', 'moved') },
  'bcs.adjust': { say: ['1'], '.08': again('nba', 'ato_vs'), '.06': again('nba', 'run_stop'), '.02': again('nba', 'halftime') },
  'bcs.aging': { say: ['21', '34', '1'], '.15': again('nba', 'aging') },
  'bcs.tempo': { say: ['100', '0'] },
  'cbcs.roster': { say: ['+3', '100'], ...Object.fromEntries([['6.27', 6.27], ['7.04', 7.04], ['4588', 4588]].map(([n, w]) => [n, from(WHY, "6.27 from the roster, 7.04 from last season's team,\n4,588 team seasons", w)])) },
  'cbcs.market': { say: ['+3'], 3453: pairsOf('cbb', 'w_spread') },
  'cbcs.net': { say: ['25', '18', '100', '+30', '1'], '.85': again('cbb', 'net'), '.51': again('cbb', 'net', 'moved') },
  'cbcs.script': { say: ['1'], '.17': again('cbb', 'chosen_dev'), '2023-24': from('public/cbcs/index.json.gz', '"lineup_from":"2023-24"') },
  'cbcs.lineups': { say: ['1'], '.51': again('cbb', 'overplay'), '.42': again('cbb', 'overplay', 'moved') },
  'cbcs.adjust': { say: ['1'], '.05': again('cbb', 'ato_vs'), '.04': again('cbb', 'run_stop') },
  'cbcs.dev': { say: ['100', '1'], '.08': again('cbb', 'dev') },
  'cbcs.portal': { say: ['1'], '.11': again('cbb', 'portal_hit'), '.02': again('cbb', 'recruit_hit') },
  'cbcs.march': { say: ['1', '16', '12', '+1'] },
  'cbcs.tempo': { say: ['100', '0'] },
  'nflc.waa': { say: ['+10'], 617: pairsOf('nfl', 'waa') },
  'nflc.fourth': { say: ['1', '4'], '.40': again('nfl', 'go_oe'), '.11': again('nfl', 'go_oe', 'moved') },
  'nflc.tells': {},
  'media.heat': {
    say: ['90', '10', '0', '50', '85'], 49740: calc(() => String(json(ODDS).claims)), 1990: from(ODDS, 'every summer from 1990 to 2023'),
    35: near(() => 100 * json(ODDS).bins[3][0]), 36: near(() => 100 * json(ODDS).bins[3][1])
  },
  'media.expected': {},
  'gm.gva': { 126: from(GMX, 'We tested every weight on how 126 people\'s later moves went and none was better than another', 126) },
  'gm.blended': { say: ['50'] },
  'gm.titles': {
    say: ['1.5'],
    10000: from('pipeline/basketball/gm/titles.py', "SIMS = int(os.environ.get('TITLE_SIMS', 10000))", 10000),
    '.024': near(() => gm().titles.brier), '.034': near(() => gm().titles.every_team), '.040': near(() => gm().titles.best_record),
    43: calc(() => gm().titles.seasons), 22: calc(() => gm().titles.favorite_won), 13: near(() => gm().titles.mid.expected), 9: calc(() => gm().titles.mid.won),
    ...all(['15', '30'], from('tools/why/gm_savant.py', '15% to +30%'))
  },
  'gm.day': { say: ['1'], '.33': near(() => gm().drafting.at_time.r), '.03': near(() => Math.abs(gm().drafting.turned_out.r)) },
  'gm.hindsight': {},
  'gm.luck': { 92: from(GMX, 'counts as about 92% obvious', 92), 8: from(GMX, 'keeps about 8% of what he becomes', 8), ...all(['1980', '1990'], from(GMX, 'an obvious pick from the 1980s and 1990s that no source calls certain keeps too much credit')) },
  'gm.payroll': {
    63: from(GMX, 'extra payroll has brought about 63% of the wins it says', 63), '2017-18': from(GMX, 'and all of them since 2017-18'),
    '2005-06': from(GMX, 'Seasons before 2005-06 are not charged, because salaries are not on file')
  },
  'gm.whatif': {},
  'gm.classes': { 2014: from(GMX, 'Each draft class since 2014', 2014) },
  'gm.coach': { say: ['1'], '.04': again('nba', 'w_talent') },
  'draft.signals': {
    say: ['1'],
    '.31': signal('pick'), '.35': near(() => json('research/why-care/draft-signals.json').together.bpm.r), '.25': near(() => json('research/why-care/draft-signals.json').together.age.r), '.11': signal('stl'), '.09': signal('blk'), '.04': signal('reach'), '.01': signal('wing'),
    2010: calc(() => json('research/why-care/draft-signals.json').drafts[0]), 2021: calc(() => json('research/why-care/draft-signals.json').drafts[1])
  },
  'draft.faced': { say: ['12'] },
  'ufc.elo': {
    say: ['8', '1', '100', '3', '50'],
    1500: from('public/ufc-savant-data.json', '1500 is a debutant'), 64: calc(() => Math.round(100 / (1 + 10 ** -.25))),
    '57.9': calc(() => json('research/why-care/ufc-rating.json').same_fights.better_record_right), '55.3': calc(() => json('research/why-care/ufc-rating.json').same_fights.rating_right), 3361: calc(() => json('research/why-care/ufc-rating.json').same_fights.fights), 2010: calc(() => json('research/why-care/ufc-rating.json').since)
  },
  'ufc.faced': { 1500: from('public/ufc-savant-data.json', '1500 is a debutant') }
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
  'cbb.predictions': from(CBB, '| 2026-27 through Dec 23 | 2,234 | 13.65 | 11.98 | 11.98 | 11.75 |'),
  'cfb.proe': from(CFB, 'Usage shares are CONTEXT whatever their reliability, because they say how much, not how good'),
  'cfb.adjust': from(CFB, '**Opponent adjustment (step 8)** beats raw at every week tested'),
  'cfb.power': from(CFB, 'The largest remaining gap to FPI is in the first four weeks (0.35)'),
  'cfb.value': from(CFB, '**Weak:** corner 0.20, safety 0.25, punter 0.21, kicker 0.14'),
  'cfb.heisman': from(CFB, 'It does mean the Savant Heisman is a quarterback in all ten seasons'),
  'intl.rapm': from(INTL, '| EuroCup (joint) | +50 ± 17 | +80 ± 38 |'),
  'intl.shotmk': from(INTL, '**xFG beats distance-only, but barely**'),
  'bcs.market': from(WHY, '| NBA wins above the market | -.02 | -.03 |'),
  'gm.hindsight': from(WHY, 'GMs whose picks or trades turned out well in one half did no better in the other'),
  'ufc.elo': from(WHY, "The rating's odds are well calibrated (said 57.0, won 57.3), but it loses to the plain record")
}
