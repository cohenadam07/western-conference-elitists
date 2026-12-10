"""honours.py — data/honours.json: the All-NBA, Defensive Player of the Year and MVP honours of every season from 2002-03, by NBA id.

    python3 honours.py      on the Mac, after Basketball-Savant's awards.json changes (once a year, after the awards)

These are the three honours the CBA's higher maximum reads (cba_engine.meets_higher_max; build_tab.honors speaks the same
language): All-NBA (any team), Defensive Player of the Year, MVP. The market model (gm_model.py) reads them as known on the
signing day, and caps a contract's market value at the maximum they allow.

Why a file of its own: awards.json lives only on the Mac (~/Basketball-Savant/out/awards.json), and the nightly cloud run
cannot read it. This is the part of it the contract grades need, plain award facts, committed. Nothing is fetched here:
awards.json is read as it stands, and a season it does not have whole (15 All-NBA, one MVP, one Defensive Player of the
Year) stops the script rather than write a gap.
"""
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.expanduser('~/Basketball-Savant/out/awards.json')
OUT = os.path.join(HERE, 'data', 'honours.json')
FROM = '2002-03'                 # three seasons before the first graded contracts (2005-06)
KINDS = {'all_nba': 'All-NBA (any team)', 'dpoy': 'Defensive Player of the Year', 'mvp': 'Most Valuable Player'}


def kinds(labels):
    """awards.json labels -> the higher maximum's honours (build_tab.honors' mapping)."""
    out = set()
    if any(x.startswith('allnba') for x in labels):
        out.add('all_nba')
    if 'dpoy' in labels:
        out.add('dpoy')
    if 'mvp' in labels:
        out.add('mvp')
    return out


def main():
    a = json.load(open(SRC))
    by = {}
    for pid, seasons in a['players'].items():
        if not pid.isdigit():
            continue
        for s, labels in seasons.items():
            h = kinds(labels)
            if s >= FROM and h:
                by.setdefault(s, {})[pid] = sorted(h)
    bad = []
    for s in sorted(by):
        n = Counter(k for v in by[s].values() for k in v)
        teams = sum(1 for pid in by[s] for x in a['players'][pid][s] if x.startswith('allnba'))
        if teams != 15 or n['mvp'] != 1 or n['dpoy'] != 1:
            bad.append(f'{s}: {teams} All-NBA, {n["mvp"]} MVP, {n["dpoy"]} DPOY')
    if bad:
        sys.exit('awards.json is not whole for: ' + '; '.join(bad))
    head = {'note': 'All-NBA (any team), Defensive Player of the Year and MVP, by season and NBA id: the honours the CBA\'s higher '
                    'maximum reads. Written by honours.py from Basketball-Savant\'s awards.json.',
            'source': f"Basketball-Savant out/awards.json, generated {a.get('generated')}", 'from': FROM, 'through': max(by), 'honours': KINDS}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w') as f:                  # one line a season, so a new season reads as one line in a diff
        f.write('{\n' + ''.join(f' {json.dumps(k)}: {json.dumps(v)},\n' for k, v in head.items()) + ' "seasons": {\n')
        f.write(',\n'.join(f'  {json.dumps(s)}: {json.dumps({pid: by[s][pid] for pid in sorted(by[s], key=int)})}' for s in sorted(by)))
        f.write('\n }\n}\n')
    print(f'{OUT}: {len(by)} seasons, {sum(len(v) for v in by.values())} player-seasons, {FROM} to {max(by)}')


if __name__ == '__main__':
    main()
