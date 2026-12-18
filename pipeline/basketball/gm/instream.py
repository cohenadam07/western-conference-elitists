"""
instream.py — season-to-date performance as a projection input for decisions made during a season,
1996-97 on (the Data Room's player-games table), using only games played before the decision date.

The in-season model is the projection model's inputs as of the last completed season, plus the season
so far: share of the season played, games and minutes, per-100-possession rates (points, assists,
turnovers, rebounds, steals, blocks, shots, free throws, threes), true shooting and usage, and
plus-minus per 100; the three main rates also times the share played (so an early-season sample counts
less). Same two-part model and regularization as proj.py.

The rates and true shooting are on the season's own footing: each is the player's minus the league's over every
game played that season before the same date (league(), point in time), and true shooting is pulled toward the
league's, not a fixed .54. B91 (Dec 2026): 1.0 read them raw against a target that is on an era footing (the
valuer), so ordinary 2020s shooting and three-point volume read as better players. Summed over everyone who had
played by Dec 1, 1.0's "this season" against what those players produced: 2002-14 x0.94-1.03, 2018 x1.09-1.14,
2023 x1.26-1.34, 2024-26 x1.35-1.47, in sample as well as out (true shooting .528 -> .561 alone was +9.9 points a
player, three-point attempts per 100 3.3 -> 6.8 +3.6, assists +2.8). Possessions are counted in minutes at the
league's pace so far (pace rose from about 91 to 99 a game). Usage and plus-minus need no footing: usage is a share
of the team's plays and plus-minus sums to zero over a game.

Point in time: version T is fit on seasons whose outcomes ended by T; a decision in season T+1 uses it.

    python3 instream.py eval     # with vs without season-to-date inputs, at Dec 15 and Feb 1 -> out/instream_eval.txt
    python3 instream.py fit      # -> out/models/instream_<T>.json
"""
import collections, gzip, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
sys.path.insert(0, HERE)
import proj  # noqa: E402
from proj import GroupKFold  # noqa: E402  (sklearn, imported only when fitting)

# the Data Room's per-season player-game tables (release 'dataroom'), kept under the fetch cache: the Mac's, or the
# cloud job's .gm-cache (gm_cloud_run.sh downloads the season in progress each run)
PG = os.path.join(os.environ.get('GM_CACHE') or os.path.expanduser('~/Basketball-Savant/cache_gm'), 'dataroom')
VERSION = 'instream-1.1'           # 1.1 (B91, Dec 2026): rates and true shooting on the season's own footing


def model_path(T, version=VERSION):
    """A version's file for season T. 1.0's are instream_<T>.json and stay exactly as they were: old versions are
    never rewritten (gm_refit.py), so every frozen grade that names instream-1.0@T keeps the model it was made with.
    Later versions are <version>_<T>.json."""
    return os.path.join(OUT, 'models', f'instream_{T}.json' if version == 'instream-1.0' else f'{version}_{T}.json')
CUTS = ('12-01', '01-01', '02-01', '03-01')
STD_NAMES = ['share', 'gp', 'mpg', 'poss_k', 'pts100', 'ast100', 'tov100', 'oreb100', 'dreb100', 'stl100', 'blk100', 'fga100', 'fta100', 'fg3a100',
             'ts', 'usg', 'pm100', 'pts100xshare', 'pm100xshare', 'ast100xshare', 'played']


NUM = ('min', 'poss', 'pts', 'ast', 'tov', 'oreb', 'dreb', 'stl', 'blk', 'fga', 'fta', 'fg3a', 'usg', 'plus_minus')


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


RATES = ('pts', 'ast', 'tov', 'oreb', 'dreb', 'stl', 'blk', 'fga', 'fta', 'fg3a')
_LEAGUE = {}


def league(PGD, y, as_of):
    """The league's totals over every player's games of season y before as_of (B91): possessions, minutes and each
    rate's count.
    Point in time (the same dates a player's own numbers use), so a decision's inputs never see later games. Summed in
    file order, each value as given, as std() sums a player's. Kept by (the table, season, date); the entry holds the
    table itself, so a freed table's id reused by another can never read its totals."""
    key = (id(PGD), y, as_of)
    if key not in _LEAGUE or _LEAGUE[key][0] is not PGD:
        by, _ = PGD[y]
        tot = dict.fromkeys(('poss', 'min') + RATES, 0)
        for ds, cols in by.values():
            sel = [i for i, d in enumerate(ds) if d < as_of]
            if sel:
                c = dict(zip(NUM, cols))
                for k in tot:
                    tot[k] += sum(c[k][i] for i in sel)
        _LEAGUE[key] = (PGD, tot)
    return _LEAGUE[key][1]


def full_dates(n, y, n_last, before=None):
    """How many game dates season y has in all, given the n it has in the data. A finished season (through
    proj.LAST_COMPLETE): its n. A season still being played holds only its dates so far, so the last finished season's
    count (n_last) stands in until it ends: 82-game seasons spanned 160, 163 and 164 dates in 2023-24 to 2025-26, so
    about 2.5% either way. (A shortened season in progress would need its own: none is scheduled.)
    B90, Dec 2026: the dates so far were taken as the whole season, so a date after the data's last game read as the
    season's end (share 1.0) and a November date in a December run as half the season.
    before: the season's dates before the decision. Given, a season in progress is never measured against dates after
    it (point in time, B91: a grade made the night of the decision and made again later read the same season length)."""
    if y <= proj.LAST_COMPLETE or not n_last:
        return n
    return max(n if before is None else before, n_last)


_N_LAST = []


def dates_last_complete():
    """How many game dates the last finished season had, from out/games.json (what snapshots.elapsed counts): the stand-in
    for a season in progress when that season's player-game table is missing. Without it a missing table brought B90
    back with no error: every date after the data's last game read as the season's end."""
    if not _N_LAST:
        g = json.load(open(os.path.join(OUT, 'games.json')))
        s = f'{proj.LAST_COMPLETE - 1}-{str(proj.LAST_COMPLETE)[2:]}'
        _N_LAST.append(len({d for v in g.get(s, {}).values() for d in v}) or None)
    return _N_LAST[0]


def share_of(PGD, y, as_of):
    """The share of season y played before as_of: its game dates before the date over the dates in the whole season."""
    by, dates = PGD[y]
    n_last = None
    if y > proj.LAST_COMPLETE:
        n_last = len(PGD[proj.LAST_COMPLETE][1]) if proj.LAST_COMPLETE in PGD else dates_last_complete()
        if not n_last:
            raise SystemExit(f'instream: season {y} is in progress and neither the {proj.LAST_COMPLETE} player-game table nor '
                             f'out/games.json gives a whole season\'s dates; its share would read as the season\'s end (B90)')
    before = sum(d < as_of for d in dates)
    return before / max(1, full_dates(len(dates), y, n_last, before))


def std(PGD, pid, y, as_of, footing=True):
    """A player's season-to-date inputs (STD_NAMES) for season y, from his games before as_of. footing=False gives
    instream-1.0's raw inputs, kept so that version's grades can be reproduced; a model file says which it was fit on."""
    if y not in PGD:
        return None
    by, dates = PGD[y]
    share = share_of(PGD, y, as_of)
    p = by.get(pid)
    sel = [i for i, d in enumerate(p[0]) if d < as_of] if p else []
    if not sel:
        return [share] + [0.0] * (len(STD_NAMES) - 2) + [0.0]
    cols = dict(zip(NUM, p[1]))
    g = lambda k: sum(cols[k][i] for i in sel)       # in file order, each value as given: the same sum as over the rows
    poss = max(1.0, g('poss'))
    if footing:                                      # B91: the season's own footing, as of the same date
        L = league(PGD, y, as_of)
        lposs = max(1.0, L['poss'])
        base = {k: 100 * L[k] / lposs for k in RATES}
        lts = L['pts'] / (2 * (L['fga'] + 0.44 * L['fta'])) if L['fga'] else 0.54
        pace = L['poss'] / L['min'] if L['min'] else 1.0      # the league's on-court possessions per player-minute so far
    else:                                            # instream-1.0: raw rates, true shooting pulled toward .54
        base, lts, pace = dict.fromkeys(RATES, 0.0), None, 1.0
    per = lambda k: 100 * g(k) / poss - base[k]
    fga, fta = g('fga'), g('fta')
    prior = 0.54 if lts is None else lts
    ts = (g('pts') + prior * 2 * 100 * 0.44) / (2 * (fga + 0.44 * fta) + 2 * 100 * 0.44) - (lts or 0)   # pulled toward it by 100 attempts
    usg = np.mean([cols['usg'][i] for i in sel])
    n = len(sel)
    x = [share, n, g('min') / n, poss / pace / 1000, per('pts'), per('ast'), per('tov'), per('oreb'), per('dreb'), per('stl'), per('blk'),
         per('fga'), per('fta'), per('fg3a'), ts, usg, 100 * g('plus_minus') / poss]
    x += [x[4] * share, x[16] * share, x[5] * share, 1.0]
    return x


def pairs(by, PGD, k, cuts=CUTS, last=proj.LAST_COMPLETE, first=1997):
    XA, XB, inn, val, grp = [], [], [], [], []
    for pid, bp in by.items():
        if not isinstance(pid, int):
            continue
        for y in range(first, last + 1):
            if y - 1 not in bp or y - 1 + k > last or y not in PGD:
                continue
            xa = proj.feats({kk: v for kk, v in bp.items() if kk <= y - 1}, y - 1)
            r = bp.get(y - 1 + k)
            for cut in cuts:
                as_of = f'{y - 1 if cut[:2] in ("10", "11", "12") else y}-{cut}'
                xs = std(PGD, pid, y, as_of)
                XA.append(xa); XB.append(xa + xs)
                inn.append(1 if r else 0); val.append(r[proj.VKEY] if r else 0.0); grp.append(str(pid))
    return np.array(XA), np.array(XB), np.array(inn), np.array(val), np.array(grp)


def evaluate():
    rows, by = proj.table()
    PGD = load()
    hp = json.load(open(os.path.join(OUT, 'proj_hp.json')))
    rep = [f'{VERSION}: decisions during the season, 1996-97 to 2025-26, players who played the season before. Out of sample, split by player.',
           'RMSE in Savant points (era footing). "this season" = the season the decision is made in (k=1 from the last completed season).', '']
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
        ver = {'version': f'{VERSION}@{T}', 'fit_through_season_end': T, 'features': proj.NAMES + STD_NAMES, 'footing': True, 'k': {}}
        for k in range(1, proj.K + 1):
            XA, XB, inn, val, grp = pairs(by, PGD, k, last=T)
            if len(val) < 500:
                continue
            ver['k'][k] = dict(proj.Model(hp['C'], hp['alpha']).fit(XB, inn, val).dump(), n=len(val))
        if only and '1' not in {str(k) for k in ver['k']}:
            # the refit's one season with no this-season model: the player-game tables are missing (review of #142)
            raise SystemExit(f'instream fit {T}: no rows for k=1 (are the player-game tables in {PG}?); nothing written')
        json.dump(ver, open(model_path(T), 'w'))
    print('in-season versions written')



def predict(m, x):
    """A stored model's expected value for one row (proj.Model.predict from its dump; snapshots._apply)."""
    z = (np.array(x) - np.array(m['mu'])) / np.array(m['sd'])
    p = 1 / (1 + math.exp(-(float(np.dot(m['logit_coef'], z)) + m['logit_icpt'])))
    return p * (float(np.dot(m['ridge_coef'], z)) + m['ridge_icpt'])


def level(y, version=VERSION, cuts=CUTS, model_season=None):
    """The stored version y-1 against season y, out of sample: at each cut, the sum of its "this season" for every
    player with games so far, over what those players produced that season. B91: instream-1.0 read x1.26-1.47 on
    2022-23 to 2025-26 (the model, not the sample: x1.37 on its own rows); 1.1 reads x1.05-1.08 at Dec 1.
    model_season=y: in sample, the model fit through season y on season y (gm_refit.py checks a new model so, before
    it ships)."""
    rows, by = proj.table()
    PGD = load()
    mdl = json.load(open(model_path(y - 1 if model_season is None else model_season, version)))
    m, footing, out = mdl['k']['1'], mdl.get('footing', False), {}
    for cut in cuts:
        as_of = f'{y - 1 if cut[:2] in ("10", "11", "12") else y}-{cut}'
        pred = act = 0.0
        n = 0
        for pid, bp in by.items():
            if not isinstance(pid, int) or y - 1 not in bp:
                continue
            xs = std(PGD, pid, y, as_of, footing)
            if not xs or not xs[1]:
                continue
            pred += predict(m, proj.feats({k: v for k, v in bp.items() if k <= y - 1}, y - 1) + xs)
            act += (bp.get(y) or {}).get(proj.VKEY, 0.0)
            n += 1
        out[cut] = {'players': n, 'expected': round(pred, 1), 'produced': round(act, 1), 'ratio': round(pred / act, 3) if act else None}
    return {'season': y, 'model': mdl['version'], 'cuts': out}


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'eval'
    if cmd == 'level':                                # python3 instream.py level <season> [version] [--in-sample] -> JSON
        a = [x for x in sys.argv[2:] if not x.startswith('--')]
        print(json.dumps(level(int(a[0]), *(a[1:2] or [VERSION]), model_season=int(a[0]) if '--in-sample' in sys.argv else None)))
    else:
        {'eval': evaluate, 'fit': fit_all}[cmd]()
