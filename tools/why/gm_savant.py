"""The GM Savant tests its light bulb cards quote, taken from a finished build into research/why-care/gm-savant.json.
Run it after a full rebuild (the nightly refresh doesn't redo these tests), then `npm run check:why`: a card whose number
moved fails until its words are changed.
    python3 tools/why/gm_savant.py [pipeline/basketball/gm/out]"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def titles(text):
    """titles.py's report: how far off the chances were on seasons it had not seen, and the 15% to 30% teams."""
    b = re.search(r'Brier score: ([\d.]+) \| best record wins: ([\d.]+) \| every team alike \(1/N\): ([\d.]+)', text)
    f = re.search(r'\((\d+) seasons\); champion was the favourite in (\d+) of (\d+)', text)
    m = re.search(r'15% to +30% +(\d+) +([\d.]+) +(\d+)', text)
    if not (b and f and m) or f[1] != f[3]:
        raise SystemExit('title_report.txt does not read as it used to')
    return {'brier': float(b[1]), 'best_record': float(b[2]), 'every_team': float(b[3]), 'seasons': int(f[3]), 'favorite_won': int(f[2]),
            'mid': {'teams': int(m[1]), 'expected': float(m[2]), 'won': int(m[3])}}


def halves(repeat, key):
    """repeat6.py: a GM's first half of decisions against his second, by date."""
    r = repeat[key]['date']
    return {'r': round(r['r'], 4), 'lo': round(r['lo'], 4), 'hi': round(r['hi'], 4), 'people': r['people']}


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'pipeline', 'basketball', 'gm', 'out')
    with open(os.path.join(out, 'title_report.txt')) as f:
        t = titles(f.read())
    with open(os.path.join(out, 'gm_repeatability.json')) as f:
        rep = json.load(f)['results']
    d = {'titles': t, 'drafting': {'at_time': halves(rep, 'drafting|at_time'), 'turned_out': halves(rep, 'drafting|turned_out')},
         'trades': {'turned_out': halves(rep, 'trades|turned_out')}}
    with open(os.path.join(ROOT, 'research', 'why-care', 'gm-savant.json'), 'w') as f:
        f.write(json.dumps(d, indent=1) + '\n')
    print(json.dumps(d))
