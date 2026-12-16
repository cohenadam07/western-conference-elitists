#!/usr/bin/env python3
"""
UFC Savant's round-by-round lines for the fights that came from ESPN (espn_fights.py), which carries fight totals only.

Two sources, in this order, each written on the fight as rsrc:

  'total'   The fight ended in round 1, so its totals are its round 1. Nothing is fetched. (All 316 fighter lines of
            2026's first-round finishes from ufcstats are the same in both tables.)
  'mirror'  github.com/Greco1899/scrape_ufc_stats, a public copy of ufcstats' tables that its author refreshes after
            each card (Adam's OK, Dec 16 2026). We read two CSV files from GitHub, under our own name. We never ask
            ufcstats.com for them, and never answer its bot check.

A fight takes the copy's rounds only if every check holds, for both fighters:
  - the copy has the same bout (both names, or one name and a shared part of the other's) within a day of our date;
  - it has every round from 1 to the round the fight ended in, and no other;
  - the rounds add up to ESPN's total on all 22 counting stats.
Otherwise the fight keeps rounds=None ("not tracked", never zero), the run says why, and the next run asks again.
The two sources were compared on Dec 16 2026 over the Dec 5 and 12 cards: all 27 fights add up.

Totals, result and every other field stay ESPN's. When ufcstats itself gives us the card, its version still replaces the
whole fight (espn_fights.replaced_by_ufcstats).

  python3 pipeline/ufc/rounds.py        dry: says what each fight without rounds would get; writes nothing
"""
import csv, io, os, re, sys
from datetime import datetime, timedelta

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from espn import UA, SourceBlocked, norm  # noqa: E402

MIRROR = 'https://raw.githubusercontent.com/Greco1899/scrape_ufc_stats/main'
PAIRS = {'SIG.STR.': 'ss', 'TOTAL STR.': 'ts', 'TD': 'td', 'HEAD': 'head', 'BODY': 'body', 'LEG': 'leg',
         'DISTANCE': 'dist', 'CLINCH': 'clinch', 'GROUND': 'ground'}        # "14 of 31": landed, attempted
COUNTS = {'KD': 'kd', 'SUB.ATT': 'sub', 'REV.': 'rev'}
STAT = ['kd', 'ss', 'ssa', 'ts', 'tsa', 'td', 'tda', 'sub', 'rev', 'ctrl', 'head', 'heada', 'body', 'bodya',
        'leg', 'lega', 'dist', 'dista', 'clinch', 'clincha', 'ground', 'grounda']


def missing(fights):
    """ESPN's fights with statistics and no round lines."""
    return [f for f in fights.values() if f.get('src') == 'espn' and f.get('stats') and f.get('round')
            and any(not x.get('rounds') for x in f['f'])]


def from_total(f):
    """A first-round finish: each fighter's total is his round 1. Their rounds, or None."""
    if f.get('round') != 1 or any(x.get(k) is None for x in f['f'] for k in STAT):
        return None
    return [[dict(r=1, **{k: x[k] for k in STAT})] for x in f['f']]


# ------------------------------------------------------------------ the copy
def get_csv(name):
    r = requests.get(f'{MIRROR}/{name}', headers={'User-Agent': UA}, timeout=60)
    if r.status_code in (401, 403, 429):
        raise SourceBlocked(f'{name}: HTTP {r.status_code}')
    if r.status_code != 200:
        raise RuntimeError(f'{name}: HTTP {r.status_code}')
    r.encoding = 'utf-8'
    return list(csv.DictReader(io.StringIO(r.text)))


def line(row):
    """One CSV row (a fighter's round) in the store's fields. Anything unreadable is None, and then won't add up."""
    out = {}
    for col, k in PAIRS.items():
        m = re.fullmatch(r'\s*(\d+) of (\d+)\s*', row.get(col) or '')
        out[k], out[k + 'a'] = (int(m.group(1)), int(m.group(2))) if m else (None, None)
    for col, k in COUNTS.items():
        m = re.fullmatch(r'\s*(\d+)(?:\.0)?\s*', row.get(col) or '')
        out[k] = int(m.group(1)) if m else None
    m = re.fullmatch(r'\s*(\d+):(\d\d)\s*', row.get('CTRL') or '')
    out['ctrl'] = int(m.group(1)) * 60 + int(m.group(2)) if m else None
    return out


def bouts(stats, events, since):
    """The copy's bouts on cards from `since` on: [{date, names: [a, b], rounds: {name: [round lines]}}]."""
    dates = {}
    for e in events:
        try:
            dates[e['EVENT'].strip()] = datetime.strptime(e['DATE'].strip(), '%B %d, %Y').strftime('%Y-%m-%d')
        except (KeyError, ValueError, AttributeError):
            continue
    out = {}
    for row in stats:
        ev, bout = (row.get('EVENT') or '').strip(), (row.get('BOUT') or '').strip()
        m = re.fullmatch(r'Round (\d+)', (row.get('ROUND') or '').strip())
        if not m or dates.get(ev, '') < since:
            continue
        b = out.setdefault((ev, bout), dict(date=dates[ev], rounds={}))
        b['rounds'].setdefault((row.get('FIGHTER') or '').strip(), []).append(dict(r=int(m.group(1)), **line(row)))
    return [dict(b, names=list(b['rounds'])) for b in out.values() if len(b['rounds']) == 2]


def parts(name):
    return {w for w in norm(name).split() if len(w) >= 4}


def same_bout(f, b):
    """The copy's name for each of f's two fighters, in f's order, or None. One name may be spelled another way
    ("Matthieu Duclos" is also "Mathieu Letho Duclos") if the other is exact."""
    a, c = (x['name'] for x in f['f'])
    hits = []
    for p, q in (b['names'], b['names'][::-1]):
        exact = (norm(a) == norm(p), norm(c) == norm(q))
        if all(exact) or (exact[0] and parts(c) & parts(q)) or (exact[1] and parts(a) & parts(p)):
            hits.append([p, q])
    return hits[0] if len(hits) == 1 else None


def near(d1, d2, days=1):
    day = lambda d: datetime.strptime(d, '%Y-%m-%d')   # noqa: E731
    return abs(day(d1) - day(d2)) <= timedelta(days=days)


def from_mirror(f, listed):
    """(both fighters' rounds, None), or (None, why not)."""
    found = [(b, n) for b in listed if near(f['date'], b['date']) for n in [same_bout(f, b)] if n]
    if not found:
        return None, 'not in the copy yet'
    if len(found) > 1:
        return None, f'{len(found)} bouts in the copy fit'
    b, names = found[0]
    out = []
    for x, n in zip(f['f'], names):
        rs = sorted(b['rounds'][n], key=lambda r: r['r'])
        if [r['r'] for r in rs] != list(range(1, f['round'] + 1)):
            return None, f'{x["name"]}: the copy has rounds {[r["r"] for r in rs]}, the fight ended in round {f["round"]}'
        for k in STAT:
            vals = [r[k] for r in rs]
            if x.get(k) is None or None in vals or sum(vals) != x[k]:
                return None, f'{x["name"]}: {k} by round {vals} does not add up to ESPN\'s {x.get(k)}'
        out.append(rs)
    return out, None


# ------------------------------------------------------------------ the store
def fill(fights, read=get_csv):
    """Put rounds on ESPN's fights, in place. Returns {total, mirror, left: [(fight, why)], error}. The copy is read only
    if a fight still needs it. A read that fails leaves those fights as they were; a refusal is raised as blocked."""
    res = dict(total=0, mirror=0, left=[], error=None, blocked=None)

    def put(f, rs, src):
        for x, r in zip(f['f'], rs):
            x['rounds'] = r
        f['rsrc'] = src
        res[src] += 1
    todo = []
    for f in missing(fights):
        rs = from_total(f)
        if rs:
            put(f, rs, 'total')
        else:
            todo.append(f)
    if not todo:
        return res
    try:
        since = (datetime.strptime(min(f['date'] for f in todo), '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        listed = bouts(read('ufc_fight_stats.csv'), read('ufc_event_details.csv'), since)
    except Exception as e:  # noqa: BLE001 — rounds are never worth the rest of the refresh
        res['blocked' if isinstance(e, SourceBlocked) else 'error'] = str(e)
        res['left'] = [(f, 'the copy could not be read') for f in todo]
        return res
    for f in todo:
        rs, why = from_mirror(f, listed)
        if rs:
            put(f, rs, 'mirror')
        else:
            res['left'].append((f, why))
    return res


def say(res):
    """One line for the log and the Control Room, or '' when there was nothing to do."""
    n, left = res['total'] + res['mirror'], len(res['left'])
    if not n and not left:
        return ''
    return (f'Rounds: {n} fight(s) filled in ({res["total"]} first-round finishes, {res["mirror"]} from the GitHub copy)'
            + (f', {left} still without' if left else '') + '.')


def main():
    from scrape import load
    fights = load('fights')
    res = fill(fights)
    print(say(res) or 'every fight from ESPN has its rounds')
    for k in ('blocked', 'error'):
        if res[k]:
            print(f'the copy could not be read: {res[k]}')
    for f, why in res['left']:
        print(f'  {f["date"]} {" vs ".join(x["name"] for x in f["f"])}: {why}')


if __name__ == '__main__':
    main()
