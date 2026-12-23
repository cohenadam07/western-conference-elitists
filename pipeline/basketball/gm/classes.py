"""classes.py — what a first-round pick is worth in its own draft (Adam, Dec 22, 2026: "not all no. 1 picks are worth the same").

The pick curve (picks.py) gives every No. 1 the same value. Here each first-rounder of a draft gets the first five seasons a man like
him went on to give: a ridge regression on what was known on draft night (prospects.json): where he went and where the boards had him,
college box impact and age (counted for more the higher he went), wingspan over height, vertical, steals, blocks, whether he played
college at all. College box impact is CBB Savant's, one scale for every draft (college_box.py): NBA Draft Savant's BPM changes source
after the 2020 draft and reads about a point and a half lower from 2022 on (B480). It counts by minutes over minutes plus 200, so 69
minutes of James Wiseman say little (the miss on a man falls from 270.0 to 265.5; 100 to 400 do as well). For those who played abroad,
box-score efficiency there stands in for the college number, each measured against its own kind (one weight for both: too few came from
abroad to learn a second). Size, reach, usage and free throws added nothing.

A slot's class value is the value of the man the boards ranked there, never less than the next slot's (the team on the clock could have
taken him too). class_factor() is that over the ordinary value of the slot from the same drafts. Grades at the time read it: a trade of
the pick in the weeks before the draft, draft rights, and what a pick is graded against that night. As it turned out keeps the ordinary slot.

Point in time: draft Y is fitted only on the drafts before it, each earlier player valued as he could be that night (the seasons he had
played and the projection of the day). The first draft with four before it is 2014; earlier drafts keep the ordinary curve, and so do
second rounds and drafts still to come.

Earlier than draft night (tested Dec 23, 2026, Adam's question; scripts in the project's gm-redesign/class-strength): the average miss on a slot
2014-2025 is 277.5 with no class at all, 278.8 or 277.6 with a class strength read from college play through Dec 20, 277.9 to 279.5 through
Feb 1, and 279.1 with the whole draft's strength as known on draft night. What helps on draft night is who is at the slot, not how
strong the class is as a whole. High school rankings (ESPN, 2007 on) a year out: no link to what a class became. So no factor before the last four weeks.

    python3 classes.py          # -> pick_classes.json (committed), out/classes_report.txt
"""
import collections, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
FILE = os.path.join(HERE, 'pick_classes.json')
VERSION = 'classes-1.1'
FIRST, SEASONS, RIDGE, SLOTS = 2014, 5, 100, 30
STEADY = 200                           # minutes of college play at which his number counts for half
LIMITS = (0.25, 2.5)                   # a class can be worth a quarter to two and a half times an ordinary one, no more
STEEP = ('production', 'age')          # these count for more at the top of a draft
PLAIN = ('reach_over_height', 'vertical', 'steals', 'blocks')


def players():
    return json.load(open(os.path.join(HERE, 'prospects.json')))['players']


def _raw(x, slot):
    """His inputs, None where not measured."""
    f = {k: x.get(k) for k in STEEP + PLAIN + ('box', 'pro_impact')}
    f['board'] = math.log(x['board']) - math.log(slot) if x.get('board') else None
    return f


def weight(x):
    """How much of a college season to believe: its minutes over themselves plus STEADY. All of it where they are not known."""
    return x['box_min'] / (x['box_min'] + STEADY) if x.get('box_min') else 1.0


def scale(rows):
    s = {}
    for k in PLAIN + ('age', 'board', 'box', 'pro_impact'):
        v = [r[k] for r in (_raw(x, x['pick']) for x in rows) if r[k] is not None]
        s[k] = (float(np.mean(v)), float(np.std(v)) or 1.0)
    return s


def design(rows, slots, s):
    out = []
    for x, k in zip(rows, slots):
        r = {a: 0.0 if v is None else (v - s[a][0]) / s[a][1] for a, v in _raw(x, k).items() if a != 'production'}
        r['production'] = r['box'] * weight(x) if x.get('box') is not None else r['pro_impact']
        out.append([1.0, math.log(k), 0.0 if x['college'] else 1.0, r['board']] + [r[a] for a in PLAIN] + [r[a] * (3.4 - math.log(k)) for a in STEEP])
    return np.array(out)


def fit(rows, values):
    """(scale, weights) of the full model, and (a, b) of the plain a + b log(slot) on the same drafts."""
    s, slots, v = scale(rows), [x['pick'] for x in rows], np.array(values)
    A = design(rows, slots, s)
    pen = RIDGE * np.diag([0, 0] + [1] * (A.shape[1] - 2))
    B = A[:, :2]
    return s, np.linalg.solve(A.T @ A + pen, A.T @ v), np.linalg.lstsq(B, v, rcond=None)[0]


def falling(v):
    """The closest curve that never rises from one slot to the next (pooled neighbors)."""
    b = []
    for x in v:
        b.append([x, 1])
        while len(b) > 1 and b[-2][0] < b[-1][0]:
            (y, n), (z, m) = b.pop(), b.pop()
            b.append([(y * n + z * m) / (n + m), n + m])
    return [x for x, n in b for _ in range(n)]


def value(rows, m):
    """(class value by slot, ordinary value by slot, each player's own value by pick) for one draft."""
    s, w, (a, b) = m
    order = sorted(rows, key=lambda x: (x.get('board') or x['pick'], x['pick']))
    curve = falling(list(design(order, range(1, len(order) + 1), s) @ w))
    plain = [a + b * math.log(k) for k in range(1, len(order) + 1)]
    return curve, plain, dict(zip([x['pick'] for x in rows], design(rows, [x['pick'] for x in rows], s) @ w))


# ---- what the grades read
_F = json.load(open(FILE)) if os.path.exists(FILE) else {'drafts': {}}


def class_factor(Y, slot):
    """The class value of a first-round slot over its ordinary value, or 1 where there is none."""
    d = _F['drafts'].get(str(Y))
    return d['factor'][slot - 1] if d and slot <= len(d['factor']) else 1.0


def choice(Y, pick):
    """The chosen man's own value less his slot's class value, over the slot's ordinary value; None where there is none."""
    d = _F['drafts'].get(str(Y))
    return (d or {}).get('choice', {}).get(str(pick))


# ---- fitting
def known(G, x, day):
    """An earlier pick's first five seasons as they could be known on a day: played, plus the projection as of it. Played means
    a season over by that day, not the calendar's: the drafts of November 2020 and July 2021 came before the next season's games."""
    aid = next((a for a in G.DRAFT_DAY if tuple(G.A[a]['drafted'][:2]) == (x['y'], x['pick'])), None)
    if not aid:
        raise SystemExit(f"classes.py: {x['name']} ({x['y']}, No. {x['pick']}) is not in the ledger as drafted")
    y0, done = x['y'] + 1, G.SN.origin(day)
    vid, last = G.vid_of(aid), y0 + SEASONS
    past = sum(G.VAL.get((vid, y)) or 0.0 for y in range(y0, min(last, done + 1)))
    return past + sum(v for y, v in G.pv(aid, day)[0].items() if max(done + 1, y0) <= y < last)


def build(G):
    P = collections.defaultdict(list)
    for x in players():
        P[x['y']].append(x)
    out = {}
    for Y in sorted(P):
        if Y < FIRST or Y not in G.DRAFT_DATE:
            continue
        before = [x for y in P if y < Y for x in P[y]]
        m = fit(before, [known(G, x, G.DRAFT_DATE[Y]) for x in before])
        curve, plain, own = value(P[Y], m)
        ok = [max(p, 25.0) for p in plain]
        f = [round(min(LIMITS[1], max(LIMITS[0], c / p)), 3) for c, p in zip(curve, ok)]
        out[str(Y)] = {'fitted_on': len(before), 'factor': f, 'class_value': [round(c, 1) for c in curve], 'ordinary': [round(p, 1) for p in plain],
                       'own_value': {str(k): round(float(v), 1) for k, v in sorted(own.items())},
                       'choice': {str(k): round((float(v) - curve[k - 1]) / ok[k - 1], 3) for k, v in sorted(own.items()) if k <= len(curve)}}
    return out


def report(G, D):
    """Out of sample by construction: each draft was priced on the drafts before it."""
    rows = [(x['y'], x['pick'], known(G, x, G.TODAY), D[str(x['y'])]) for x in players() if str(x['y']) in D and x['y'] < int(G.TODAY[:4])]
    e = lambda f, r=rows: math.sqrt(np.mean([(f(d, k) - v) ** 2 for _, k, v, d in r]))
    slot, cls, own = (lambda d, k: d['ordinary'][k - 1]), (lambda d, k: d['class_value'][k - 1]), (lambda d, k: d['own_value'][str(k)])
    rows = [r for r in rows if r[1] <= len(r[3]['ordinary'])]
    ys = sorted({r[0] for r in rows})
    better = sum(e(cls, [r for r in rows if r[0] == y]) < e(slot, [r for r in rows if r[0] == y]) for y in ys)
    c = np.corrcoef([own(d, k) - cls(d, k) for _, k, _, d in rows], [v - cls(d, k) for _, k, v, d in rows])[0, 1]
    top = [r for r in rows if r[1] <= 5]
    L = [f'{VERSION}: drafts {ys[0]} to {ys[-1]}, each priced on the drafts before it, {len(rows)} first-rounders, first five seasons (played so far plus projection)',
         f'typical miss: ordinary slot value {e(slot):.1f}, class value {e(cls):.1f} (better in {better} of {len(ys)} drafts), the man himself {e(own):.1f}',
         f'top five picks: {e(slot, top):.1f}, {e(cls, top):.1f}, {e(own, top):.1f}',
         f'who was taken, against the class value of the slot: r {c:.2f} with what he went on to give over it', '',
         'the No. 1 pick, class value over ordinary: ' + ', '.join(f"{y} {d['factor'][0]:.2f}" for y, d in D.items())]
    return {'slot': e(slot), 'class': e(cls), 'own': e(own), 'choice_r': float(c), 'better': better, 'drafts': len(ys)}, L


def main():
    import classes                         # grade.py's copy: the fit reads no class value, its own last one included
    classes._F['drafts'] = {}
    import grade as G
    D = build(G)
    r, L = report(G, D)
    if not (r['class'] < r['slot'] and r['choice_r'] > 0):
        raise SystemExit('class values do not beat the ordinary slot values out of sample: not written\n' + '\n'.join(L))
    json.dump({'version': VERSION, 'test': {k: round(v, 3) for k, v in r.items()}, 'drafts': D}, open(FILE, 'w'), indent=0)
    open(os.path.join(OUT, 'classes_report.txt'), 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
