"""Put the finished seasons' adjusted EPA into the published archive, and change nothing else in it.

    python3 adjepa/patch_archive.py ../../public/football-savant-data.json

Run after build_state.py. nflverse has revised its expected points since the archive was built, so a full rebuild would
move thousands of numbers this has nothing to do with. The adjustment is added to the plain EPA the card already shows,
exactly as build.py does it. Running it twice gives the same file.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from build import ADJUSTED, OTHERS, add_adjusted, load_adjusted  # noqa: E402
from metrics import METRICS  # noqa: E402

KEYS = [k for _, _, k, _ in ADJUSTED] + list(OTHERS)


def patch(j):
    """Changes j in place. Returns {season: men given the stat}."""
    have = [m for m in j['cfg']['metrics'] if m['key'] not in KEYS]
    order = [m['key'] for m in METRICS]
    for new in (m for m in METRICS if m['key'] in KEYS):
        before = order[order.index(new['key']) - 1]                # right after the stat it follows on the card
        have.insert([m['key'] for m in have].index(before) + 1, new)
    j['cfg']['metrics'] = have
    done = {}
    for y, season in j['data'].items():
        rows = load_adjusted(int(y), finished=True)
        for p in season['players']:
            p.pop('ax', None)
            p.pop('axs', None)
            for k in KEYS:
                p['m'].pop(k, None)
            add_adjusted(p, rows)
            done[y] = done.get(y, 0) + ('ax' in p or 'axs' in p or 'rsepa' in p['m'])
    return done


if __name__ == '__main__':
    path = sys.argv[1]
    with open(path) as f:
        text = f.read()
    j = json.loads(text)
    assert json.dumps(j, separators=(',', ':'), allow_nan=False) == text, 'the archive would not be written back as it was'
    done = patch(j)
    with open(path, 'w') as f:
        f.write(json.dumps(j, separators=(',', ':'), allow_nan=False))
    print({y: n for y, n in sorted(done.items()) if n})
