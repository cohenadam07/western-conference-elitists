"""
instream.py — season-to-date performance as a projection input for decisions made during a season,
1996-97 on (the Data Room's player-games table), using only games played before the decision date.

The in-season model is the projection model's inputs as of the last completed season (proj.feats base), plus
the season so far: the share of his team's games he has missed (1.2: until then a star out since October was still
projected for 63 points and gave 48), share of the season played, games and minutes, per-100-possession rates (points, assists,
turnovers, rebounds, steals, blocks, shots, free throws, threes), true shooting and usage, and
plus-minus per 100; the three main rates also times the share played (so an early-season sample counts
less). The rates are measured against the league's own that season, up to the same date (1.1, Dec 2026: raw until then,
so as threes and scoring rose every player looked better than he was, and in-season projections ran high). Same two-part model and regularization as proj.py.
A player back after sitting out all of last season counts too (1.2), from his last season played, with a mark that says so.
What the season so far comes to as player value is an input of its own (1.3, pace()): out of sample, by player, over 14,600 player-seasons, the
error for this season went from 44.1 to 39.8 at Dec 20 and from 41.3 to 33.9 at Feb 1; men on pace for 150+ points more than last season gave
178 and were read at 122, now 171. Tested against it: taking what he has given off the season's forecast, or a model fit on the rest of the
season alone, instead of the share of the season left; both were worse from December on.

Point in time: version T is fit on seasons whose outcomes ended by T; a decision in season T+1 uses it.

    python3 instream.py eval     # with vs without season-to-date inputs, at Dec 15 and Feb 1 -> out/instream_eval.txt
    python3 instream.py fit      # -> out/models/instream_<T>.json
"""
import bisect, collections, gzip, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
sys.path.insert(0, HERE)
import proj  # noqa: E402
from proj import GroupKFold  # noqa: E402  (sklearn, imported only when fitting)

# the Data Room's per-season player-game tables (release 'dataroom'), kept under the fetch cache: the Mac's, or the
# cloud job's .gm-cache (gm_cloud_run.sh downloads the season in progress each run)
PG = os.path.join(os.environ.get('GM_CACHE') or os.path.expanduser('~/Basketball-Savant/cache_gm'), 'dataroom')
VERSION = 'instream-1.4'           # 1.2 (Dec 23, 2026): games missed so far, men back from a missed season; 1.3 (Dec 23): what he is giving this season (pace()); 1.4: proj-1.3's inputs
CUTS = ('12-01', '01-01', '02-01', '03-01')
STD_NAMES = ['share', 'gp', 'mpg', 'poss_k', 'pts100', 'ast100', 'tov100', 'oreb100', 'dreb100', 'stl100', 'blk100', 'fga100', 'fta100', 'fg3a100',
             'ts', 'usg', 'pm100', 'pts100xshare', 'pm100xshare', 'ast100xshare', 'played']


MISS_NAMES = ['missed', 'missedxshare', 'healthyxmissed', 'healthyxmissedxshare', 'back', 'backxhealthy']
TEAM_GAMES = {1999: 50, 2012: 66, 2020: 72, 2021: 72}


NUM = ('min', 'poss', 'pts', 'ast', 'tov', 'oreb', 'dreb', 'stl', 'blk', 'fga', 'fta', 'fg3a', 'usg', 'plus_minus')


RATE_COLS = ('pts', 'ast', 'tov', 'oreb', 'dreb', 'stl', 'blk', 'fga', 'fta', 'fg3a', 'plus_minus')
RATES = ('pts100', 'ast100', 'tov100', 'oreb100', 'dreb100', 'stl100', 'blk100', 'fga100', 'fta100', 'fg3a100', 'pm100')


class Seasons:
    """The player-game tables by season, each read once when first asked for, holding only what std() uses: per
    player, the dates and each number column as tuples, in file order, with each value exactly as the source gave it
    (an int stays an int: Python sums ints exactly and floats with compensation, so turning them into one float
    array moves the last digit). All 31 seasons this way cost about 200 MB; as Python rows they cost 656 MB, which
    with everything else put each step over 1 GB (the Mac ran out of memory running two at once)."""

    def __init__(self):
        self.files = {int(f.split('-')[-2]) + 1: os.path.join(PG, f) for f in (os.listdir(PG) if os.path.isdir(PG) else [])
                      if f.startswith('nba-player_games-') and f.endswith('.json.gz')}
        self.mem = {}
        self.league = {}           # season -> (dates, the league's running totals after each)

    @staticmethod
    def _league(ds, vals):
        """(dates, running league totals of NUM through each date; usage summed by possessions played)."""
        day = collections.defaultdict(lambda: np.zeros(len(NUM)))
        for d, v in zip(ds, vals):
            v = np.array(v, float)
            v[NUM.index('usg')] *= v[NUM.index('poss')]
            day[d] += v
        ds = sorted(day)
        return ds, np.cumsum([day[d] for d in ds], 0)

    def league_rates(self, y, as_of):
        """The league's rates that season in games before the date, under RATES' names; None before the first game."""
        self[y]
        ds, tot = self.league[y]
        n = bisect.bisect_left(ds, as_of)
        if not n:
            return None
        t = dict(zip(NUM, tot[n - 1]))
        L = {k: 100 * t[c] / t['poss'] for k, c in zip(RATES, RATE_COLS)}
        L['ts'] = t['pts'] / (2 * (t['fga'] + 0.44 * t['fta']))
        L['usg'] = t['usg'] / t['poss']
        return L

    def __contains__(self, y):
        return y in self.files

    def __len__(self):
        return len(self.files)

    def __getitem__(self, y):
        if y not in self.mem:
            d = json.load(gzip.open(self.files[y]))
            col = {k: i for i, k in enumerate(d['columns'])}
            rows = d.pop('rows')
            del d
            by = collections.defaultdict(list)
            for r in rows:
                by[r[col['player_id']]].append(r)
            dates = sorted({r[col['date']] for r in rows})
            del rows
            ci = [col[k] for k in NUM]
            one = {}                                       # one object per distinct value (keyed by type: 15 and 15.0 stay apart)
            same = lambda v: one.setdefault((type(v), v), v)
            self.league[y] = self._league([r[col['date']] for rs in by.values() for r in rs], ([r[i] or 0 for i in ci] for rs in by.values() for r in rs))
            self.mem[y] = ({p: (tuple(same(r[col['date']]) for r in rs), tuple(tuple(same(r[i] or 0) for r in rs) for i in ci))
                            for p, rs in by.items()}, dates)
            del by
        return self.mem[y]


_SHARED = None


def shared():
    """The one lazy instance a process uses (grade, snapshots)."""
    global _SHARED
    if _SHARED is None:
        _SHARED = Seasons()
    return _SHARED


def load():
    return shared()


def share_of(dates, y, as_of, days):
    """How much of season y was played before as_of: its game days before it over all of them. The season not yet complete is
    counted against the middle one of the last three complete seasons, not against itself (B482). days: season -> game days."""
    full = len(dates)
    if y > proj.LAST_COMPLETE:
        full = max(full, sorted(days(k) for k in range(proj.LAST_COMPLETE - 2, proj.LAST_COMPLETE + 1))[1])
    return bisect.bisect_left(dates, as_of) / max(1, full)


def std(PGD, pid, y, as_of):
    """The season so far (STD_NAMES), games before the date only; each rate less the league's over the same games."""
    if y not in PGD:
        return None
    by, dates = PGD[y]
    share = share_of(dates, y, as_of, lambda k: len(PGD[k][1]) if k in PGD else 0)
    p = by.get(pid)
    sel = [i for i, d in enumerate(p[0]) if d < as_of] if p else []
    if not sel:
        return [share] + [0.0] * (len(STD_NAMES) - 1)
    L = PGD.league_rates(y, as_of)
    cols = dict(zip(NUM, p[1]))
    g = lambda k: sum(cols[k][i] for i in sel)       # in file order, each value as given: the same sum as over the rows
    poss = max(1.0, g('poss'))
    r = {k: 100 * g(c) / poss - L[k] for k, c in zip(RATES, RATE_COLS)}
    att = g('fga') + 0.44 * g('fta')
    r['ts'] = (g('pts') + L['ts'] * 2 * 44) / (2 * att + 2 * 44) - L['ts']           # pulled toward the league's by 44 attempts
    r['usg'] = float(np.mean([cols['usg'][i] for i in sel])) - L['usg']
    n = len(sel)
    r.update(share=share, gp=n, mpg=g('min') / n, poss_k=poss / 1000, played=1.0)
    r.update({f'{k}xshare': r[k] * share for k in ('pts100', 'pm100', 'ast100')})
    return [float(r[k]) for k in STD_NAMES]


def inputs(bp, y, xs, ys):
    """Everything the in-season model reads: a player last seen in season y (last season, or the one before when he sat it out), and xs, his
    season so far (std) in season ys."""
    x = proj.feats({k: v for k, v in bp.items() if k <= y}, y, base=True)
    h = x[proj.BASE_NAMES.index('healthy')] / 10
    miss = 1 - min(1.0, xs[1] / (xs[0] * TEAM_GAMES.get(ys, 82))) if xs[0] > 0 else 0.0
    back = float(y < ys - 1)
    return x + xs + [miss, miss * xs[0], h * miss, h * miss * xs[0], back, back * h / 10]


WORTH_COLS = [STD_NAMES.index(n) for n in ('pts100', 'ast100', 'tov100', 'oreb100', 'dreb100', 'stl100', 'blk100', 'fga100', 'fta100', 'fg3a100', 'ts', 'usg', 'pm100')]
PACE_NAMES = ['sofar', 'rate_now', 'rate_nowxload', 'rate_nowxpace', 'leap']
PACE_PULL, LOAD_PULL, MIN_POSS = 1500, 0.25, 300        # possessions of what he was before; seasons of the load he had before; for the weights
_WORTH_ROWS = {}


def worth(by, PGD, last=proj.LAST_COMPLETE):
    """[constant, weights]: a season's player value per 100 possessions read off the rates in the box score (WORTH_COLS), least squares by
    possessions over every season from 1996-97 through `last`. A day inside a season has no player value of its own; this is its stand-in."""
    if not _WORTH_ROWS:
        for pid, bp in by.items():
            for y, r in bp.items() if isinstance(pid, int) else ():
                if 1997 <= y <= proj.LAST_COMPLETE and y in PGD and r['poss82'] >= MIN_POSS:
                    xs = std(PGD, pid, y, f'{y}-09-30')
                    if xs[-1]:
                        _WORTH_ROWS[(pid, y)] = [1.0] + [xs[c] for c in WORTH_COLS] + [100 * r[proj.VKEY] / r['poss82'], math.sqrt(r['poss82'])]
    A = np.array([v for (_, y), v in _WORTH_ROWS.items() if y <= last])
    return np.linalg.lstsq(A[:, :-2] * A[:, -1:], A[:, -2] * A[:, -1], rcond=None)[0]


def pace(x, w):
    """What he is giving this season (1.3), from inputs() and the weights of worth(): his value so far; his value per 100 possessions, this
    season's pulled toward his last three by PACE_PULL possessions; that over his load, at this season's pace pulled toward his fullest and at the
    pace alone; and how far it is from what he was. Without it a real leap or fall was believed only half: rates and minutes were read one by one,
    never as what they come to (Cooper Flagg in December 2026, read near his rookie year while giving nearly four times it)."""
    x = np.asarray(x, float)
    s = {n: x[..., len(proj.BASE_NAMES) + STD_NAMES.index(n)] for n in ('share', 'poss_k', 'played')}
    was, load = x[..., proj.BASE_NAMES.index('rate3')], x[..., proj.BASE_NAMES.index('load3')]
    rate = w[0] + x[..., [len(proj.BASE_NAMES) + c for c in WORTH_COLS]] @ np.asarray(w[1:])
    share, poss = np.maximum(s['share'], 0.02), 1000 * s['poss_k'] * s['played']
    now = (rate * poss + was * PACE_PULL) / (poss + PACE_PULL)
    at_pace = s['poss_k'] / share
    full = (s['poss_k'] + load * LOAD_PULL) / (share + LOAD_PULL)
    return np.stack([rate * poss / 100, now, 10 * now * full, 10 * now * at_pace, 10 * (now - was) * full], axis=-1)


def last_seen(bp, ys, xs=None):
    """The season a decision during ys starts from: last season, or the one before if he sat last season out and has played in this one. None: neither."""
    return ys - 1 if ys - 1 in bp else ys - 2 if ys - 2 in bp and xs is not None and xs[-1] else None


_ROWS = {}


def rows(by, PGD, cuts=CUTS, last=proj.LAST_COMPLETE, first=1997):
    """[(player, season, inputs without the season so far, inputs with it)] on each of the cut days: the same for every horizon and every
    version, so worked out once."""
    key = (cuts, last, first)
    if key not in _ROWS:
        _ROWS[key] = out = []
        for pid, bp in by.items():
            if not isinstance(pid, int):
                continue
            for y in range(first, last + 1):
                if (y - 1 not in bp and y - 2 not in bp) or y not in PGD:
                    continue
                for cut in cuts:
                    xs = std(PGD, pid, y, f'{y - 1 if cut[:2] in ("10", "11", "12") else y}-{cut}')
                    y0 = last_seen(bp, y, xs)
                    if y0 is not None:
                        out.append((pid, y, proj.feats({k: v for k, v in bp.items() if k <= y0}, y0, base=True), inputs(bp, y0, xs, y)))
    return _ROWS[key]


def pairs(by, PGD, k, cuts=CUTS, last=proj.LAST_COMPLETE, first=1997, w=None):
    use = [r for r in rows(by, PGD, cuts, proj.LAST_COMPLETE, first) if r[1] - 1 + k <= last]
    XB = np.array([r[3] for r in use])
    if use:
        XB = np.c_[XB, pace(XB, worth(by, PGD, last) if w is None else w)]
    then = [by[r[0]].get(r[1] - 1 + k) for r in use]
    return (np.array([r[2] for r in use]), XB, np.array([1 if t else 0 for t in then]),
            np.array([t[proj.VKEY] if t else 0.0 for t in then]), np.array([str(r[0]) for r in use]))


def evaluate():
    rows, by = proj.table()
    PGD = load()
    hp = json.load(open(os.path.join(OUT, 'proj_hp.json')))
    rep = [f'{VERSION}: decisions during the season, 1996-97 to 2025-26, players who played the season before. Out of sample, split by player.',
           'RMSE in points (era footing). "this season" = the season the decision is made in (k=1 from the last completed season).', '']
    for cut in ('12-15', '02-01'):
        for k, label in ((1, 'this season'), (2, 'next season'), (3, 'two seasons on')):
            XA, XB, inn, val, grp = pairs(by, PGD, k, cuts=(cut,))
            pa, pb = np.zeros(len(val)), np.zeros(len(val))
            for tr, te in GroupKFold(5).split(XA, val, grp):
                pa[te] = proj.Model(hp['C'], hp['alpha']).fit(XA[tr], inn[tr], val[tr]).predict(XA[te])[1]
                pb[te] = proj.Model(hp['C'], hp['alpha']).fit(XB[tr], inn[tr], val[tr]).predict(XB[te])[1]
            ra, rb = math.sqrt(np.mean((pa - val) ** 2)), math.sqrt(np.mean((pb - val) ** 2))
            rep.append(f'as of {cut}, {label:15}: without season-to-date {ra:6.1f}, with {rb:6.1f}  ({1 - rb / ra:+.0%})   n={len(val)}')
    open(os.path.join(OUT, 'instream_eval.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


def fit_all():
    rows, by = proj.table()
    PGD = load()
    hp = json.load(open(os.path.join(OUT, 'proj_hp.json')))
    only = os.environ.get('GM_FIT_ONLY')
    for T in ([int(only)] if only else range(2001, proj.LAST_COMPLETE + 1)):
        w = worth(by, PGD, T)
        ver = {'version': f'{VERSION}@{T}', 'fit_through_season_end': T, 'features': proj.BASE_NAMES + STD_NAMES + MISS_NAMES + PACE_NAMES, 'worth': [float(v) for v in w], 'k': {}}
        for k in range(1, proj.K + 1):
            XA, XB, inn, val, grp = pairs(by, PGD, k, last=T, w=w)
            if len(val) < 500:
                continue
            ver['k'][k] = dict(proj.Model(hp['C'], hp['alpha']).fit(XB, inn, val).dump(), n=len(val))
        json.dump(ver, open(os.path.join(OUT, 'models', f'instream_{T}.json'), 'w'))
    print('in-season versions written')


if __name__ == '__main__':
    {'eval': evaluate, 'fit': fit_all}[sys.argv[1] if len(sys.argv) > 1 else 'eval']()
