"""
build.py: grades one person's takes and writes the file the page reads.

    python3 build.py bill_simmons            # -> public/media/bill-simmons.json and public/media/index.json

Each take keeps its words, its source, how it was read, its chance that day, the chance on later days, how it came out and one line of what happened.
The sentence is made from the numbers; only `fact` takes carry a typed one.
"""
import concurrent.futures, importlib, json, os, sys
import base
import price as P
import teams as T
import claims as C

OUT = os.path.join(base.REPO, 'public', 'media')
TEAM = dict(zip('ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS'.split(),
                'Atlanta,Boston,Brooklyn,Charlotte,Chicago,Cleveland,Dallas,Denver,Detroit,Golden State,Houston,Indiana,the Clippers,the Lakers,Memphis,Miami,Milwaukee,Minnesota,New Orleans,New York,Oklahoma City,Orlando,Philadelphia,Phoenix,Portland,Sacramento,San Antonio,Toronto,Utah,Washington'.split(',')))
GROUP = {'beats': 'players', 'top': 'players', 'more': 'players', 'ppg': 'players', 'gone': 'players', 'best': 'players', 'duo': 'players', 'champ3': 'players', 'worst_class': 'draft',
         'title': 'teams', 'wins': 'teams', 'seed': 'teams', 'final': 'playoffs', 'series': 'playoffs', 'trade': 'moves'}
FACT = {'sixers-2014': 'teams', 'streak-2013': 'teams', 'suns-sale-2022': 'business', 'ishbia-2022': 'business', 'tnt-2024': 'business', 'davis-mvp-2014': 'players', 'luka70-2024': 'players', 'wemby-dpoy-2024': 'players',
        'tatum-olympics-2024': 'players', 'mathurin-2025': 'players', 'chet-2022': 'draft', 'embiid-first-2014': 'draft', 'exum-2014': 'draft'}
FACE = {'dwight-houston-2013': 'Dwight Howard', 'love-lakers-2014': 'Kevin Love', 'love-draft-2014': 'Kevin Love', 'davis-mvp-2014': 'Anthony Davis', 'own-teams-2014': 'Kevin Durant', 'durant-stays-2014': 'Kevin Durant',
        'embiid-first-2014': 'Joel Embiid', 'exum-2014': 'Dante Exum', 'aldridge-2015': 'LaMarcus Aldridge', 'kawhi-2018': 'Kawhi Leonard', 'knicks-2019': 'Marcus Morris Sr.', 'nets-2019': 'Kevin Durant', 'chet-2022': 'Chet Holmgren',
        'luka70-2024': 'Luka Dončić', 'wemby-dpoy-2024': 'Victor Wembanyama', 'mitchell-2024': 'Donovan Mitchell', 'tatum-olympics-2024': 'Jayson Tatum', 'reid-2025': 'Naz Reid', 'reaves-2025': 'Austin Reaves',
        'kd-spurs-2025': 'Kevin Durant', 'mathurin-2025': 'Bennedict Mathurin', 'warriors-lebron-2026': 'LeBron James', 'nash-2012': 'Steve Nash', 'nets-trade-2013': 'Kevin Garnett', 'dirk-2012': 'Dirk Nowitzki', 'lebron5-2022': 'LeBron James',
        'queen-2025': 'Derik Queen', 'pelicans-2019': "De'Andre Hunter"}
LOGO = {'sixers-2014': 'PHI', 'suns-sale-2022': 'PHX', 'ishbia-2022': 'PHX', 'mazzulla-2023': 'BOS', 'heat-2020': 'MIA', 'suns-finals-2022': 'PHX', 'finals-three-2024': 'DEN', 'finals-2025': 'DEN', 'four-advance-2026': 'SAS', 'okc-indy-2026': 'OKC'}


W = 'https://en.wikipedia.org/wiki/'
SAW = {'sixers-2014': "Coaching Savant's season records", 'davis-mvp-2014': W + 'Stephen_Curry',
       'suns-sale-2022': W + 'Robert_Sarver', 'ishbia-2022': W + 'Mat_Ishbia', 'mazzulla-2023': W + 'Joe_Mazzulla', 'luka70-2024': 'https://www.nba.com/news/luka-doncic-mavericks-record-73-points', 'wemby-dpoy-2024': W + 'Victor_Wembanyama',
       'tatum-olympics-2024': 'https://bleacherreport.com/articles/10131229-steve-kerr-benches-jayson-tatum-again-frustrates-fans-in-usa-olympic-win-vs-serbia', 'mathurin-2025': W + '2025_NBA_Finals', 'tnt-2024': W + 'NBA_on_TNT'}        # where a plain fact was checked; picks, trades and signings are in GM Savant's list
CLOSE = {'wallace-2006': "A close one. By Basketball-Reference's VORP he was worth a win more than our forecast, not fewer",
         'artest-2009': "A close one. By Basketball-Reference's VORP it goes the other way: Ariza 3.8, Metta World Peace 3.5"}        # test_takes.py finds these
WIN = 31.7                                # points to a win, as GM Savant counts them


def wins(v):
    """A player's points as wins above a replacement."""
    v = v / WIN
    return f'{v:.0f}' if abs(v) >= 9.95 else f'{v:.1f}'


def cap(s):
    return s[0].upper() + s[1:]


def th(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def last(name):
    parts = [p for p in name.split() if p not in ('Jr.', 'Sr.', 'II', 'III', 'IV')]
    return name if name == 'Metta World Peace' else ' '.join(parts[1:]) or name


def say(t, g):
    """One plain line: what happened."""
    c, i, k = t['claim'], g['info'], t['claim']['kind']
    n = lambda v: f'{v:,.0f}'
    if k == 'fact':
        return c['out']
    if k == 'streak':
        y = max(i['runs'], key=lambda y: i['runs'][y][0])
        return f"The longest in those ten seasons was {i['runs'][y][0]}, by {TEAM[T.team_codes.canon(i['runs'][y][1])]} in {base.season(int(y))}"
    if k == 'beats':
        done = [v for v in i['got'] if v is not None]
        so = '' if None not in i['got'] else ' so far'
        if not any(done):
            return 'He has not played yet'
        had = f"Worth {wins(sum(done))} wins" if sum(done) >= 0 else f"Cost his teams {wins(-sum(done))} wins"
        return f"{had}{so}, against a forecast of {wins(i['line'] / c.get('x', 1))} over the {len(i['got'])} seasons"
    if k == 'top':
        r = [(v, i['seasons'][0] + j) for j, v in enumerate(i['ranks']) if v]
        if not r:
            return 'His first season is under way'
        b = min(r)
        one = f"{th(b[0])} in the league in {base.season(b[1])}" if len(i['ranks']) == 1 else f"His best season ranked {th(b[0])}, in {base.season(b[1])}"
        return one
    if k == 'more':
        if all(v == 0 for v in i['totals'].values()):
            return 'Five seasons to play'
        return ', '.join(f'{last(x)} {wins(v)}' for x, v in sorted(i['totals'].items(), key=lambda kv: -kv[1])) + ' wins'
    if k == 'ppg':
        return f"He averaged {i['got'][0]}" + (', the most in the league' if c.get('lead') and g['result'] == 'right' else f" in {base.season(c['y'])}")
    if k == 'gone':
        ys = [y for y in P.BY[i['who'][0]] if y >= i['seasons'][0]]
        return f'He has played {["no", "one", "two", "three", "four", "five", "six"][len(ys)]} more seasons'
    if k == 'best':
        a = i['class_top'][0]
        me = [j for j, (v, nm) in enumerate(i['class_top']) if nm == c['who']]
        return f"{last(c['who'])} {wins(i['got_sum'])} wins, {last(a[1])} {wins(a[0])}" + (', the best of that class' if c.get('class') else '')
    if k == 'worst_class':
        o = sorted(i['classes'].items(), key=lambda kv: -kv[1])
        return f"The {['most', 'second most', 'third most'][[y for y, _ in o].index(str(c['y']) if str(c['y']) in i['classes'] else c['y'])]} valuable of the {['', '', '', '', '', '', '', '', 'eight', 'nine'][len(o)]} classes"
    if k == 'duo':
        return 'The top five: ' + ', '.join(last(x) for _, x in i['order'])
    if k == 'champ3':
        return ('Top three on the champions of ' + ', '.join(map(str, i['won']))) if i['won'] else 'Never on a champion in those 12 seasons, as a top-three man'
    if k == 'title':
        return ('They won in ' + ', '.join(map(str, i['won']))) if i['won'] else 'The titles went to ' + ', '.join(TEAM[x] for x in i['champions'].values())
    if k == 'wins':
        return 'The season is under way' if not i['record'] else f"{i['record'][c['team']][0]}-{i['record'][c['team']][1]}"
    if k == 'seed':
        r = i['record'][c['team']]
        return f"{r[0]}-{r[1]}, {'tied for ' if i['ties'] > 1 else ''}{th(i['place'])} in the {'East' if c['team'] in C.EAST else 'West'}"
    if k == 'series':
        out = []
        for x, (w, l) in i['result'].items():
            a, b = x.split('-')
            win, lose, s = (a, b, f'{w}-{l}') if w > l else (b, a, f'{l}-{w}')
            out.append(f'{cap(TEAM[win])} beat {TEAM[lose]} {s}')
        return '. '.join(out)
    if k == 'final':
        return 'The season is under way' if not i['finalists'] else f"{' and '.join(cap(TEAM[x]) if j == 0 else TEAM[x] for j, x in enumerate(i['finalists']))} made it. {cap(TEAM[i['champion']])} won"
    if k == 'trade':
        v = i['turned_out']
        return f"{cap(TEAM[T.team_codes.canon(i['team'])])} {'came out' if i['done'] else 'is'} {wins(abs(v))} wins {'ahead' if v > 0 else 'behind'}{'' if i['done'] else ' so far'}"
    raise SystemExit(k)


def one(t):
    g = C.grade(t)
    c, i = t['claim'], g['info']
    face = next((w for w in i.get('who', []) if isinstance(w, int)), None) or (C.man(FACE[t['id']], int(t['day'][:4]))[0] if t['id'] in FACE else None)
    team = c.get('team') or LOGO.get(t['id']) or (c.get('a') if c['kind'] == 'series' else None) or (i.get('legs') or [[None]])[0][0]
    young = c['kind'] in ('beats', 'top', 'more', 'best', 'champ3', 'ppg') and c.get('n', 3) >= 5 and not t['id'].startswith(('porzingis', 'smart', 'giannis', 'wemby'))
    r = {k: t[k] for k in ('id', 'day', 'words', 'about', 'url', 'where', 'own', 'volume', 'read')}
    r.update({'near': t['day_is_the_articles'], 'flip': t.get('flip'), 'pick': t.get('pick', False), 'group': FACT.get(t['id']) or ('moves' if c['kind'] in ('fact',) else 'draft' if young else GROUP.get(c['kind'], 'teams')),
              'kind': c['kind'], 'face': face, 'team': T.team_codes.canon(team) if team else None, 'chance': g['chance'], 'heat': g['heat'], 'result': g['result'], 'settled': g['settled'], 'now': g.get('now'),
              'line': g['line'], 'out': say(t, g), 'who': c.get('who') if isinstance(c.get('who'), str) else None, 'saw': SAW.get(t['id']), 'close': CLOSE.get(t['id']), 'side': TEAM[T.team_codes.canon(i['team'])] if c['kind'] == 'trade' else None})
    keep = ('seasons', 'line', 'forecast', 'got', 'bar', 'rank', 'ranks', 'totals', 'class_top', 'got_sum', 'classes', 'order', 'won', 'record', 'place', 'result', 'finalists', 'champion', 'champions', 'at_time', 'turned_out', 'deal', 'n_like', 'runs')
    r['info'] = {k: i[k] for k in keep if k in i}
    if c['kind'] in ('beats', 'top', 'more', 'best', 'worst_class', 'duo', 'trade'):
        w = lambda v: None if v is None else round(v / WIN, 2)
        for k, v in r['info'].items():
            if k in ('got', 'forecast'):
                r['info'][k] = [w(x) for x in v]
            elif k in ('line', 'bar', 'got_sum', 'at_time', 'turned_out') and isinstance(v, (int, float)):
                r['info'][k] = w(v)
            elif k in ('totals', 'classes'):
                r['info'][k] = {a: w(b) for a, b in v.items()}
            elif k in ('class_top', 'order'):
                r['info'][k] = [[w(a), b] for a, b in v]
    if isinstance(i.get('like'), list):
        r['info']['like'] = i['like'][:6]
    return r


def record(rows):
    """Right and wrong over settled takes; over the priced ones, how many the chances add up to."""
    s = [r for r in rows if r['result'] != 'open']
    p = [r for r in s if r['chance'] is not None]
    return {'takes': len(rows), 'settled': len(s), 'right': sum(r['result'] == 'right' for r in s), 'open': len(rows) - len(s), 'priced': len(p), 'priced_right': sum(r['result'] == 'right' for r in p),
            'expected': round(sum(r['chance'] for r in p), 1), 'spread': round(sum(r['chance'] * (1 - r['chance']) for r in p) ** .5, 1)}


def main(mod):
    M = importlib.import_module('takes.' + mod)
    with concurrent.futures.ProcessPoolExecutor(4) as ex:
        rows = sorted(ex.map(one, M.T, chunksize=6), key=lambda r: (r['day'], r['id']))
    d = {**M.PER, 'graded': C.TODAY, 'through': base.season(P.LAST), 'record': record(rows), 'by': {g: record([r for r in rows if r['group'] == g]) for g in ('draft', 'players', 'teams', 'playoffs', 'moves', 'business')}, 'takes': rows}
    d['odds'] = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calibration.json')))
    os.makedirs(OUT, exist_ok=True)
    json.dump(d, open(os.path.join(OUT, M.PER['slug'] + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump({'people': [{**M.PER, 'graded': C.TODAY, 'record': d['record']}]}, open(os.path.join(OUT, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    return d


if __name__ == '__main__':
    d = main(sys.argv[1] if len(sys.argv) > 1 else 'bill_simmons')
    print(d['record'])
    for g, r in d['by'].items():
        print(g, r)
    for r in d['takes']:
        print(f"{r['day']} {r['id']:22s} {str(r['heat']):>4s} {r['result']:5s} {r['group']:8s} {r['face'] or r['team']} | {r['out']}")
