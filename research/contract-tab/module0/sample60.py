"""Disagreement classification, part 1: 60 players drawn at random (seed 20261123) from everyone with a
box-score line in 2000-01..2025-26 (BR season totals, GM Savant facts). Fetches ESPN contracts and the
BR player page for each; Bender comes from the cached season files. Writes sample60.json (facts + URLs).
Polite: one process, per-host spacing (fetch.py), checkpoint after every player."""
import gzip
import json
import os
import random

import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), '..', '..', '..', 'pipeline', 'basketball', 'contracts'))
from diskguard import guard  # noqa: E402
import test40

FACTS = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out/facts'
OUT = os.path.join(os.getcwd(), 'sample60.json')


def draw():
    seen = {}
    for y in range(2001, 2027):
        for brid, tm, mins, name in json.load(gzip.open(f'{FACTS}/totals_{y}.json.gz')):
            seen.setdefault(brid, name)
    ids = sorted(seen)
    taken = set(json.load(open('results.json')))
    pool = [i for i in ids if i not in taken]
    rnd = random.Random(20261123)
    return [(seen[i], i) for i in rnd.sample(pool, 60)]


def main():
    guard(__file__.split('/')[-1])
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for name, brid in draw():
        r = res.get(brid) or {'name': name}
        if not r.get('espn_id'):
            r['espn_id'] = test40.espn_id(name)
            r['espn'] = test40.espn(r['espn_id']) if r['espn_id'] else {}
        if not r.get('br'):
            r['br'] = test40.br(brid)
        res[brid] = r
        json.dump(res, open(OUT, 'w'), indent=1)
        print(f"{name}: espn {len(r['espn'])}, br {len(r['br'].get('salaries', {}))}", flush=True)
    print('blocked:', sorted(test40.BLOCKED))


if __name__ == '__main__':
    main()
