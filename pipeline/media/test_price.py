"""
test_price.py: do the chances hold up? Claims about players on July 1 of past summers, priced with what was known then, against what happened.

The kinds takes turn into: he beats the forecast by a margin, he has a top-N season (within three seasons, and a star within five), one man gives
more than another, and points a game.
    python3 test_price.py <first> <last>     # every summer from first to last -> $MEDIA_WORK/calib_<first>.json (run a few spans at once)
    python3 test_price.py sum                # all of them together -> calibration.json, which the page shows; off by over 3 points anywhere fails
    python3 test_price.py published          # our forecasts against the ones GM Savant shows for four signings; off by over 2% fails
"""
import glob, json, os, sys
import numpy as np
import price as P
import claims as C

HORIZON = 3


def claims(T, rng):
    """(priced chance, came true) for every claim of the summer after season T."""
    day, out = f'{T}-07-01' if T != 2020 else '2020-10-15', []          # 2019-20 ended in August
    men = sorted((p for p, bp in P.BY.items() if T in bp), key=str)
    f = {p: P.forecast(p, day) for p in men}
    top = sorted(men, key=lambda p: -sum(v or 0 for v in f[p]['v'][:HORIZON]))[:120]
    path = {p: P.futures(p, day, HORIZON)[0][:, :HORIZON] for p in top}
    act = {p: np.array([P.actual(p, T + k) for k in range(1, HORIZON + 1)]) for p in top}
    F = {p: sum(f[p]['v'][:HORIZON]) for p in top}
    for p in top:
        for m in (.5, 1.0, 1.5):
            out.append(('beats', (path[p].sum(1) > m * F[p]).mean(), act[p].sum() > m * F[p]))
        for n in (5, 10, 25, 50):
            b = P.bar(n, T)
            ranks = min(P.rank_in(p, T + k)[0] or 999 for k in range(1, HORIZON + 1))
            out.append(('top', (path[p].max(1) >= b).mean(), ranks <= n))
    if T + 5 <= P.LAST:                                             # "a star": a top-30 season within five
        for p in top:
            b, ranks = P.bar(30, T), min(P.rank_in(p, T + k)[0] or 999 for k in range(1, 6))
            out.append(('star', (P.futures(p, day, 5)[0][:, :5].max(1) >= b).mean(), ranks <= 30))
    for p in top[:60]:
        for k in (1, 2):
            v, _ = C.scoring(p, None, day, k)
            now, then = C.points().get(p, {}).get(T), C.points().get(p, {}).get(T + k, (0, 0))
            for up in (-2, 2, 5) if now else ():
                out.append(('points', (v >= now[0] + up).mean(), then[0] >= now[0] + up))
    for _ in range(150):
        a, b = rng.choice(len(top), 2, replace=False)
        x, y = path[top[a]].sum(1), path[top[b]].sum(1)
        out.append(('pair', (x[:, None] > y[None, :]).mean(), act[top[a]].sum() > act[top[b]].sum()))
    return out


# a signing, its day, its years, and the average a season GM Savant forecast for it, from its page
PUBLISHED = (('Dwyane Wade', 2010, '2010-07-08', 4, 391.5), ('Baron Davis', 2008, '2008-07-09', 3, 257.0), ('Paul Millsap', 2013, '2013-07-10', 2, 198.1), ('Draymond Green', 2015, '2015-07-09', 4, 199.6))


def published():
    off = 0
    for who, y, day, n, want in PUBLISHED:
        got = sum(P.forecast(P.find(who, y), day)['v'][:n]) / n
        off = max(off, abs(got / want - 1))
        print(who, y, round(got, 1), 'GM Savant', want)
    return off > .02


def together():
    g = [c for f in sorted(glob.glob(os.path.join(P.base.WORK, 'calib_[12]*.json'))) for c in json.load(open(f))]
    p, h = np.array([c[1] for c in g]), np.array([c[2] for c in g], float)
    bins = []
    for i in range(10):
        m = (p >= i / 10) & ((p < (i + 1) / 10) | (i == 9))
        bins.append([round(float(p[m].mean()), 3), round(float(h[m].mean()), 3), int(m.sum())])
    json.dump({'what': 'every summer from 1990 to 2023, each man priced on that day and looked up later', 'claims': len(g), 'bins': bins}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calibration.json'), 'w'))
    print(len(g), bins)
    return any(abs(a - b) > .03 for a, b, _ in bins)


if __name__ == '__main__':
    if len(sys.argv) == 2:
        sys.exit({'sum': together, 'published': published}[sys.argv[1]]())
    a, b = (int(x) for x in sys.argv[1:3]) if len(sys.argv) > 2 else (1995, 2023)
    got = [c for T in range(a, b + 1) for c in claims(T, np.random.default_rng(T))]
    json.dump([(k, float(p), bool(h)) for k, p, h in got], open(os.path.join(P.base.WORK, f'calib_{a}.json'), 'w'))
