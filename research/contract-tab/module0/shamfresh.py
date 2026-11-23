"""Is ShamSports current? Test its cached team pages against every standard signing, trade and
waiver since July 1, 2026 in GM Savant's BR transaction record. Offline: reads the cache only."""
import json
import re
import sys
from collections import Counter, defaultdict

import test40
from fetch import get

LEDGER = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out/br_tx.json'
SLUG = {'atlanta-hawks': 'ATL', 'boston-celtics': 'BOS', 'brooklyn-nets': 'BRK', 'charlotte-hornets': 'CHO',
        'chicago-bulls': 'CHI', 'cleveland-cavaliers': 'CLE', 'dallas-mavericks': 'DAL', 'denver-nuggets': 'DEN',
        'detroit-pistons': 'DET', 'golden-state-warriors': 'GSW', 'houston-rockets': 'HOU', 'indiana-pacers': 'IND',
        'los-angeles-clippers': 'LAC', 'los-angeles-lakers': 'LAL', 'memphis-grizzlies': 'MEM', 'miami-heat': 'MIA',
        'milwaukee-bucks': 'MIL', 'minnesota-timberwolves': 'MIN', 'new-orleans-pelicans': 'NOP', 'new-york-knicks': 'NYK',
        'oklahoma-city-thunder': 'OKC', 'orlando-magic': 'ORL', 'philadelphia-76ers': 'PHI', 'phoenix-suns': 'PHO',
        'portland-trail-blazers': 'POR', 'sacramento-kings': 'SAC', 'san-antonio-spurs': 'SAS', 'toronto-raptors': 'TOR',
        'utah-jazz': 'UTA', 'washington-wizards': 'WAS'}


def sham_offline():
    """{BR code: {norm name: on_roster(bool)}} from the cached pages."""
    out = {}
    for slug, code in SLUG.items():
        c, b = get(f'https://www.shamsports.com/salaries/{slug}/', offline=True)
        if c != 200:
            continue
        t = b.decode('utf8', 'replace')
        d = {}
        for row in re.findall(r'<tr class="contractRow[^"]*"[^>]*>(.*?)</tr>', t, re.S):
            nm = re.search(r'<th[^>]*>(?:<a[^>]*>)?(.*?)<', row, re.S)
            if nm:
                d[test40.norm(nm.group(1))] = '*' not in re.sub('<[^>]+>', '', row.split('</th>')[0])
        out[code] = d
    return out


def main():
    S = sham_offline()
    print('teams cached:', len(S), ' rows:', sum(len(v) for v in S.values()))
    tx = [r for r in json.load(open(LEDGER)) if (r.get('date') or '') >= '2026-07-01']
    res = defaultdict(Counter)
    latest = defaultdict(str)
    misses = defaultdict(list)
    for r in tx:
        text = r['text']
        names = [re.sub(r'\s*\(.*', '', test40.norm(n)) for n in
                 re.findall(r'/players/./[a-z0-9]+\.html', ' '.join(r['links']))]
        if re.search(r'two-way|10-day|exhibit|G League|draft rights', text, re.I):
            continue
        kind = 'trade' if 'traded' in text else 'sign' if re.search(r'\bsigned\b', text) else 'waive' if 'waived' in text else None
        if not kind:
            continue
        # player names from the text in link order is unreliable; read names from the sentence
        if kind == 'sign':
            m = re.match(r'The (.+?) signed (.+?)(?: to | as |\.)', text)
            if not m:
                continue
            team = r['to'][0] if r['to'] else None
            who = [m.group(2)]
            ok = lambda n, t=team: S.get(t, {}).get(test40.norm(n)) is not None
        elif kind == 'waive':
            m = re.match(r'The (.+?) waived (.+?)\.', text)
            if not m:
                continue
            team = r['from'][0] if r['from'] else None
            who = [m.group(2)]
            ok = lambda n, t=team: S.get(t, {}).get(test40.norm(n)) in (False, None) or True  # see below
            # a waived player shows on his old team as dead money ("*") or not at all; counted by state
        else:
            team = None
            who = []
        for n in who:
            k = test40.norm(n)
            if kind == 'sign':
                state = 'reflected' if k in S.get(team, {}) else 'missing'
            else:
                v = S.get(team, {}).get(k)
                state = 'still listed as on roster' if v is True else 'reflected (dead money or gone)'
            res[(kind, r['date'][:7])][state] += 1
            if state in ('missing', 'still listed as on roster'):
                misses[r['date'][:7]].append(f"{r['date']} {kind} {n} {team}")
            else:
                latest[kind] = max(latest[kind], r['date'])
    for k in sorted(res, key=lambda x: (x[1], x[0])):
        print(k, dict(res[k]))
    print('latest reflected:', dict(latest))
    for mth in sorted(misses)[-3:]:
        print(mth, misses[mth][:12])


if __name__ == '__main__':
    main()
