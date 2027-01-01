"""
price.py: what a player was expected to give on the day somebody talked about him, and the chance that what was said would come true.

  forecast(pid, day)      GM Savant's own forecast (gm/proj.py, gm/instream.py), the version fitted only on seasons finished by then: points above a
                          replacement player in each of the next ten seasons. The same numbers GM Savant grades a signing with that day.
  futures(pid, day)       what really happened to the men most like him before that day: the LIKE past player-seasons with the closest forecasts and
                          ages, each one's next seasons moved by how far his forecast was from this one's. Nothing later than the day is used.
  chance(claim, day)      the share of those futures in which the claim comes true.

A claim is fixed by rules in claims.py before its result is looked up. Calibration: test_price.py.
"""
import bisect, collections, functools, glob, json, math, os
import numpy as np
import base  # noqa: F401  (paths)
import instream, proj

proj.OUT = instream.OUT = base.OUT
instream.PG = base.PG
proj.HERE = instream.HERE = base.GM
MODELS = os.path.join(base.OUT, 'models')                            # fit.py
ROWS = json.load(open(os.path.join(base.OUT, 'model_seasons.json')))
GAMES = json.load(open(os.path.join(base.OUT, 'games.json')))
BY = collections.defaultdict(dict)
for r in ROWS:
    BY[r['id']][r['y']] = r
NAME = {r['id']: r['name'] for r in ROWS}
NOW = max(r['y'] for r in ROWS)                                     # the season under way (2027 is 2026-27)
LAST = proj.LAST_COMPLETE
LIKE = 250
K = 10
_g = lambda y: GAMES[base.season(y)]
END = {y: (max(d for v in _g(y).values() for d in v) if y >= 1997 else f'{y}-04-20') for y in range(1980, NOW + 1)}
START = {y: (min(d for v in _g(y).values() for d in v) if y >= 1997 else f'{y - 1}-11-01') for y in range(1980, NOW + 1)}
PGD = instream.Seasons()


def origin(day):
    done = [y for y, d in END.items() if d < day and y <= LAST]
    return max(done) if done else None


def in_season(day):
    for y in END:
        if START[y] <= day and (day < END[y] or y > LAST):
            return y
    return None


@functools.lru_cache(None)
def model(kind, T):
    T = min(max(T, {'proj': 1985, 'instream': 2001, 'picks': 1990}[kind]), LAST)
    return json.load(open(os.path.join(MODELS, f'{kind}_{T}.json')))


def _apply(m, X):
    Z = (np.atleast_2d(X) - np.array(m['mu'])) / np.array(m['sd'])
    p = 1 / (1 + np.exp(-(Z @ np.array(m['logit_coef']) + m['logit_icpt'])))
    return p, p * (Z @ np.array(m['ridge_coef']) + m['ridge_icpt'])


@functools.lru_cache(None)
def forecast(pid, day, draft=None):
    """{'first': first season forecast, 'v': ten values, 'model', 'basis'}; the season under way counts whole (what he has given plus the rest)."""
    T, bp, ys = origin(day), BY.get(pid, {}), in_season(day)
    past = {y: r for y, r in bp.items() if T and y <= T}
    if past:
        y0 = None
        if ys and ys - 1 == T and T >= 2001 and max(past) >= T - 1 and isinstance(pid, int):
            xs = instream.std(PGD, pid, ys, day)
            y0 = instream.last_seen({k: 1 for k in past}, ys, xs)
        if y0 is not None:
            m = model('instream', T)
            x = instream.inputs(past, y0, xs, ys)
            x = x + [float(v) for v in instream.pace(x, m['worth'])]
            v = [float(_apply(m['k'][str(k)], x)[1][0]) if str(k) in m['k'] else None for k in range(1, K + 1)]
            return {'first': T + 1, 'v': v, 'model': m['version'], 'basis': 'with the season so far'}
        y = max(past)
        m, gap = model('proj', T), T - y
        own = gap and m.get('gap')
        x = proj.gap_feats(past, y, gap) if own else proj.feats(past, y)
        v = []
        for k in range(1, K + 1):
            mk = (m['gap'] if own else m['k']).get(str(k if own else k + gap))
            v.append(float(_apply(mk, x)[1][0]) if mk else None)
        if not own and proj.is_torn(pid, y, day):
            v = [a * m['torn'][i > 0] if a and a > 0 else a for i, a in enumerate(v)]
        return {'first': T + 1, 'v': v, 'model': m['version'], 'basis': 'last three seasons'}
    if draft:
        m = model('picks', T or 1990)
        slot = min(draft[1], 60)
        v = [max(0.0, s[slot - 1]) for s in m['by_season_after_draft']][:K]
        return {'first': draft[0] + 1, 'v': v + [None] * (K - len(v)), 'model': m['version'], 'basis': f'pick {draft[1]} in {draft[0]}'}
    return None


def actual(pid, y):
    """What he gave in season y, era footing; the season under way is not a result yet."""
    if y > LAST:
        return None
    r = BY.get(pid, {}).get(y)
    return r['valuer'] if r else 0.0


# ---- men like him
@functools.lru_cache(None)
def _bank(T):
    """Every player-season that ended by T - 1, with its forecast by the model of T (fitted on outcomes through T) and what came next."""
    m = model('proj', T)
    F, A, H, who = [], [], [], []
    for pid, bp in BY.items():
        for y in bp:
            if y < T and y >= 1980:
                F.append(proj.feats({k: v for k, v in bp.items() if k <= y}, y))
                A.append([bp[y + k]['valuer'] if y + k in bp else 0.0 for k in range(1, K + 1)])
                H.append(T - y)
                who.append((pid, y, int(bp[y]['age'] or 26)))
    X = np.array(F)
    V = np.stack([_apply(m['k'][str(k)], X)[1] if str(k) in m['k'] else np.zeros(len(X)) for k in range(1, K + 1)], 1)
    return V, np.array(A), np.array(H), np.array([w[2] for w in who]), who


@functools.lru_cache(None)
def _three():
    out = {}
    for f in glob.glob(os.path.join(base.OUT, 'three_*.json')):
        out.update(json.load(open(f)))
    return out


def three(pid, y):
    """His forecast for the three seasons after y, a season, as of that summer. Saved by `fit.py three`, since it takes a minute and a half for everybody. None before 1985, the first summer with a forecast."""
    return _three().get(f'{pid},{y}')


def futures(pid, day, need=1, draft=None, n=LIKE):
    """(paths, who): `n` possible next ten seasons for him, each a real career's with the gap between the two forecasts added. need: seasons the
    claim looks at; only men with that many seasons since are used. A man with no NBA season yet is compared with the men picked near him."""
    T = origin(day)
    f = forecast(pid, day, draft)
    if f is None:
        return None, None
    need = min(need, K)
    if f['basis'].startswith('pick'):
        return _rookies(draft, T, need, np.array([v or 0.0 for v in f['v']]))
    V, A, H, ages, who = _bank(max(T, 1987))
    ok = H >= need
    me = np.array([0.0 if v is None else v for v in f['v']])
    k = min(need, 5)
    W = np.array([1, .8, .64, .51, .41][:k])
    d = np.sqrt((((V[:, :k] - me[:k]) ** 2) * W).sum(1) / W.sum()) + 6.0 * np.abs(ages - age_on(pid, T))
    d[~ok] = np.inf
    d[[i for i, w in enumerate(who) if w[0] == pid]] = np.inf
    i = np.argsort(d, kind='stable')[:n]
    i = i[np.isfinite(d[i])]
    return np.where(A[i] == 0.0, 0.0, A[i] + (me - V[i])), [who[j] for j in i]


@functools.lru_cache(None)
def _picks():
    out = []
    for y, d in base.drafts().items():
        for rnd, ov, team, pid, name in d['picks']:
            out.append((y, ov, pid, name, [BY.get(pid, {}).get(y + k, {}).get('valuer', 0.0) for k in range(1, K + 1)]))
    return out


def _rookies(draft, T, need, me):
    """Men picked within two spots of him (three past the 10th pick, five past the 20th) in the 25 drafts whose first `need` seasons are over."""
    y0, s = draft
    w = 2 if s <= 10 else 3 if s <= 20 else 5
    near = [p for p in _picks() if abs(p[1] - s) <= w and p[0] + need <= T and p[0] >= T - need - 25]
    return np.array([p[4] for p in near]), [(p[2], p[0], 0, p[3]) for p in near]


def age_on(pid, T, draft=None):
    bp = {y: r for y, r in BY.get(pid, {}).items() if y <= T}
    if bp:
        y = max(bp)
        return int(bp[y]['age'] or 26) + T - y
    return 20


@functools.lru_cache(None)
def bar(rank, T):
    """What the rank-th best season of a year is worth: the middle of the last ten complete seasons by T."""
    vs = []
    for y in range(max(1980, T - 9), T + 1):
        s = sorted((r['valuer'] for r in ROWS if r['y'] == y), reverse=True)
        vs.append(s[rank - 1])
    return float(np.median(vs))


def rank_in(pid, y):
    s = sorted(((r['valuer'], r['id']) for r in ROWS if r['y'] == y), key=lambda t: -t[0])
    for i, (v, p) in enumerate(s, 1):
        if p == pid:
            return i, v
    return None, 0.0


def find(name, y=None):
    """The one player of that name (seasons near y when given). Stops if there is none or more than one."""
    ids = {i for i, n in NAME.items() if base.norm(n) == base.norm(name)}
    if y and len(ids) > 1:
        ids = {i for i in ids if any(abs(k - y) <= 2 for k in BY[i])}
    if len(ids) != 1:
        raise SystemExit(f'{name}: {len(ids)} players found')
    return ids.pop()
