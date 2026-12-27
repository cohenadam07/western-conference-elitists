"""pay_buys.py: how many points a salary buys, on the Value tab's price of a player (Adam, Dec 24, 2026: "a 1a is just more valuable if they can be
the driver of a championship team. The goal is championships.").

Until now every point cost the same here. The Value tab (contract_value/title_price.py) prices a season by how much likelier it makes a title, and
the two pages have to agree on whether a man is worth his pay. Here:

  1. every player-season since 2005-06 gets the Value tab's worth, a share of that season's cap; it counts who carries the offense (Dec 24, 2026:
     his settled usage over his position's, from the Value tab's own file), so a man the offense runs through is worth more than his points say;
  2. the points that players worth about that much gave are averaged, by era: that is what pay of that size buys.

Men paid what they are worth so come out at nothing on average, stars or not. The points stay points: the title a star makes likelier is not in them, which
matters, because titles are counted on their own (whatif.py) and would be in the sum twice.

    python3 pay_buys.py        # after grade.py's inputs -> out/pay_buys.json: {era: [[share of the cap, points], ...]}
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
sys.path.insert(0, os.path.join(HERE, '..', 'contract_value'))
import title_price as T  # noqa: E402
COURT = os.path.join(HERE, '..', '..', '..', 'public', 'contract-value', 'court')
ERAS = ((2006, 2011), (2012, 2017), (2018, 2023), (2024, 2099))          # one collective bargaining agreement each
MINIMUM = 0.015                # the most a man on a one-year minimum counts, a share of the cap (two years' service). He fills a spot on the roster that has to be
                               # filled at that pay anyway, so it buys nothing; a man worth 2% of the cap gave 20 to 24 points, two thirds of a win
AT = (0.02, 0.03, 0.045, 0.06, 0.08, 0.10, 0.125, 0.15, 0.175, 0.20, 0.25, 0.30, 0.35, 0.42, 0.50, 0.62, 0.80)
NEAR = 0.25                    # how wide a neighborhood is averaged, as a share of the pay itself (and no less than WIDE)
WIDE = 0.01


def carries(season):
    """{player id: his settled usage over the average at his position}, the sixth number of the Value tab's court file."""
    f = os.path.join(COURT, season + '.json')
    return {k: v[5] or 0.0 for k, v in json.load(open(f)).items()} if os.path.exists(f) else {}


def seasons():
    """[(season's end year, worth, points, name)], finished seasons."""
    P, t = json.load(open(T.FILE)), T.odds()
    out, use = [], {s: carries(s) for s in P['seasons']}
    for r in json.load(open(os.path.join(OUT, 'model_seasons.json'))):
        k = P['seasons'].get(r['season'])
        if k is None or not r['gp']:
            continue
        m = r['min'] / r['gp']
        up = float(T.rise(r['rating'] * m / 48, m, P['free'], t, carry=P['load'] * use[r['season']].get(str(r['id']), 0.0))) * min(1.0, r['gp'] / r['team_games'])
        out.append((r['y'], max(P['floor'], k * up), r['valuer'], r['name']))
    return out


def curve(w, v):
    """The average points at each size of pay: a straight line through the players near it, weighted by nearness, never falling, never under zero."""
    pts = [[MINIMUM, 0.0]]
    for x in AT:
        h = max(WIDE, NEAR * x)
        q = np.maximum(0.0, 1 - ((w - x) / h) ** 2)
        if (q > 0).sum() < 8:                                   # too few players that good: the last slope runs on
            continue
        a = np.stack([np.ones_like(w), w - x], 1)
        pts.append([x, float(np.linalg.lstsq(a * np.sqrt(q)[:, None], v * np.sqrt(q), rcond=None)[0][0])])
    top = 0.0
    for p in pts:
        top = p[1] = round(max(top, p[1]), 1)
    return pts


def build():
    S = seasons()
    return {f'{a}-{b}': curve(*(np.array([x[i] for x in S if a <= x[0] <= b]) for i in (1, 2))) for a, b in ERAS}


def buys(pts, share):
    """The points pay of this share of the cap buys."""
    if share <= pts[0][0]:
        return pts[0][1]
    if share >= pts[-1][0]:
        (a, p), (b, q) = pts[-2:]
        return q + (share - b) * (q - p) / (b - a)
    return float(np.interp(share, *zip(*pts)))


if __name__ == '__main__':
    B = build()
    json.dump(B, open(os.path.join(OUT, 'pay_buys.json'), 'w'), indent=0)
    for e, p in B.items():
        print(e, ' '.join(f'{x:.0%}:{v:.0f}' for x, v in p))
