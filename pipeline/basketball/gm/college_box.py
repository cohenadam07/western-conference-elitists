"""college_box.py — one scale for what first-rounders did in college (B480, found Dec 23, 2026).

NBA Draft Savant's BPM comes from two sources: Barttorvik for the drafts of 2010 to 2020, DraftBallr (with a few from Sports-Reference)
after that. On the same college play the second reads about a point and a half lower from the 2022 draft on, so classes could not be set
side by side and the class values took a change of source for a change in players. This puts CBB Savant's own box impact (public/cbb/s,
per 70 possessions, every season rated the same way) on each man in prospects.json as `box`, from his last college season before the draft, with its minutes as `box_min`.

CBB Savant had no 2011-12 or 2012-13 season until Jan 1, 2027, and the grades were made without them, so they are left out here (LATER) until
somebody takes them in and runs this, classes.py and the grades again. Those two drafts, and P.J. Hairston (2014, by way of the G League), get it from their Barttorvik BPM by the
straight line through the drafts of 2010 to 2020 that have both, and carry `box_est`. A man of a later draft it does not have stays without.

    python3 college_box.py          # adds box to prospects.json, run it once a year after the draft's men are added
"""
import gzip, json, os, re, unicodedata
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'prospects.json')
CBB = os.path.abspath(os.path.join(HERE, '..', '..', '..', 'public', 'cbb', 's'))
ALSO = {'omarispellman': 'omarirasulalaspellman'}        # listed there under his full name
LATER = {2012, 2013}                   # the years those two college seasons ended
ONE_SOURCE = 2020                      # last draft whose BPM is Barttorvik's


def key(name):
    s = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z]', '', re.sub(r'\b(jr|sr|ii|iii|iv)\b\.?', '', s))


def season(year):
    """{name: (minutes, box impact, age)} of the season that ended in a year, or None where there is none to use. Of two men with
    one name the one who played more is kept."""
    f = os.path.join(CBB, f'{year - 1}-{year % 100:02d}.json.gz')
    if year in LATER or not os.path.exists(f):
        return None
    d, out = json.load(gzip.open(f)), {}
    c = {n: i for i, n in enumerate(d['cols'])}
    for p, v in zip(d['players'], d['values']['bi']['r']):
        k = key(p[c['name']])
        if v is not None and (k not in out or p[c['min']] > out[k][0]):
            out[k] = (p[c['min']], v, p[c['age']])
    return out


def add(players):
    by = {y: season(y) for y in {x['y'] for x in players}}
    for x in players:
        for f in ('box', 'box_min', 'box_est'):
            x.pop(f, None)
        hit = (by[x['y']] or {}).get(ALSO.get(key(x['name']), key(x['name']))) if x['college'] else None
        if hit and not (hit[2] and x.get('age') and abs(hit[2] - x['age']) > 1.5):        # a namesake is not him
            x['box'], x['box_min'] = round(hit[1], 2), hit[0]
    both = [x for x in players if x['y'] <= ONE_SOURCE and 'box' in x and x.get('bpm') is not None]
    line = np.polyfit([x['bpm'] for x in both], [x['box'] for x in both], 1)
    for x in players:
        if x['college'] and x.get('bpm') is not None and 'box' not in x and x['y'] <= ONE_SOURCE:
            x['box'], x['box_est'] = round(float(np.polyval(line, x['bpm'])), 2), True
    return line, len(both)


def dump(d):
    rows = ',\n'.join(json.dumps(x, ensure_ascii=False) for x in d['players'])
    open(FILE, 'w').write('{"note": ' + json.dumps(d['note'], ensure_ascii=False) + ',\n "players": [\n' + rows + '\n]}\n')


if __name__ == '__main__':
    d = json.load(open(FILE))
    line, n = add(d['players'])
    dump(d)
    P = [x for x in d['players'] if x['college']]
    print(f"box = {line[0]:.3f} x BPM {line[1]:+.3f} on {n} men; {sum('box' in x for x in P)} of {len(P)} college men have one,",
          f"{sum('box_est' in x for x in P)} estimated; without: {[x['name'] for x in P if 'box' not in x]}")
