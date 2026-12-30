"""
proj.py — Module 3's projection model, built fresh: a player's expected value (rating.py, 82-game footing)
in each of the next ten seasons, with the chance he is not in the league at all.

Two parts per horizon k = 1..5, from what was known at the end of season t:
  P(in the league in t+k)          logistic regression
  E[value in t+k | in the league]  ridge regression
  E[value in t+k] = P x E[value | in the league]
Inputs: age (bands, and each band times last season's value), value and possessions in t, t-1, t-2 (zero
and a flag when he did not play), years in the league, draft slot (log), undrafted, drafted before 1979; how good he is
when healthy (1.1); his best season of the three, counted more the younger he is, how far he fell from it, his usage, and
a torn ACL, Achilles or knee tendon he is not back from (1.2).

A player who sat out all of season t has a model of his own (GAP, 1.2): most such players never come back, and the main
one, which knows only that he last played a year earlier, said 53 points a season for good ones who gave 15.

Regularization is chosen by cross-validation on the seasons through 1999-2000 and then fixed, so no later
season helps choose it. Tests are out of sample, split by player (all of a player's seasons in one fold).

Point in time: fit(T) uses only pairs whose outcome season ends by T, so a projection made as of a date in
or after season T+1 sees nothing later. Fits start at T = 1985 (five seasons of outcomes); a decision before
mid-1985 uses that fit and is flagged early-era.

    python3 proj.py eval        # the out-of-sample test -> out/proj_eval.txt
    python3 proj.py choose      # the regularization, by cross-validation -> model_settings.json (in the repo: a change is a pull request)
    python3 proj.py fit         # every point-in-time version -> out/models/proj_<T>.json
"""
import collections, functools, json, math, os, sys
import numpy as np
# sklearn (152 MB to import) only where a model is fitted: the daily chain applies stored coefficients and never needs it


def GroupKFold(n):
    from sklearn.model_selection import GroupKFold as G
    return G(n)

HERE = os.path.dirname(os.path.abspath(__file__))
VKEY = os.environ.get('GM_VALUE', 'valuer')      # valuer: era footing (each season scaled to the all-season league total); value82: raw
OUT = os.path.join(HERE, 'out')
SETTINGS = os.path.join(HERE, 'model_settings.json')     # in the repo, so every machine fits with the same ones (B635)
VERSION = 'proj-1.4'            # 1.1 (Dec 2026): how good he is when he plays, apart from how much he played last season; 1.2 (Dec 23): growth, usage, injuries; 1.3 (Dec 23): how little he has played; 1.4 (Dec 23): a tear is a share of the healthy forecast
K = int(os.environ.get('GM_K', 10))
BANDS = [(0, 21), (22, 23), (24, 25), (26, 27), (28, 29), (30, 31), (32, 33), (34, 99)]
LAST_COMPLETE = int(os.environ.get('GM_LAST_COMPLETE', 2026))   # 2025-26; the season in progress is never a target (gm_refit.py moves it)


def settings(kind):
    with open(SETTINGS) as f:
        return json.load(f)[kind]


def keep_settings(kind, new):
    with open(SETTINGS) as f:
        S = json.load(f)
    S[kind] = new
    with open(SETTINGS, 'w') as f:
        f.write(json.dumps(S, indent=1) + '\n')


def table():
    rows = json.load(open(os.path.join(OUT, 'model_seasons.json')))
    by = collections.defaultdict(dict)
    for r in rows:
        by[r['id']][r['y']] = r
    return rows, by


def feats(by_p, y):
    """Features for a player as of the end of season y (his row in y exists)."""
    r0 = by_p[y]
    r1, r2 = by_p.get(y - 1), by_p.get(y - 2)
    age = int(r0['age']) if r0['age'] is not None else 26        # whole years: 25.93 is 25
    yrs = sum(1 for yy in by_p if yy <= y)
    dp = r0.get('draft_pick')
    pre79 = dp is None and min(by_p) <= 1981
    und = dp is None and not pre79
    v0, v1, v2 = r0[VKEY], (r1 or {}).get(VKEY, 0.0), (r2 or {}).get(VKEY, 0.0)
    x = [v0, v1, v2, r0['poss82'] / 1000, (r1 or {}).get('poss82', 0) / 1000, 1.0 if r1 else 0.0, 1.0 if r2 else 0.0,
         yrs, math.log(dp) if dp else 0.0, 1.0 if und else 0.0, 1.0 if pre79 else 0.0]
    for a, b in BANDS:
        inb = 1.0 if a <= age <= b else 0.0
        x += [inb, inb * v0]
    h = healthy(r0, r1, r2)
    return x + h + growth(age, v0, v1, v2, r0, h[0]) + little(r0, r1, r2, age, dp, yrs)


def growth(age, v0, v1, v2, r0, rate):
    """Room to grow, and what kind of player he is (1.2; Adam, Dec 23, 2026: "it shouldn't be as simple as under 27 so improvement
    expected"). A young player who dips has mostly shown how good he can be: his best season of the three, times the years he is short of 27,
    and how far he fell from it. Usage: a young player his team runs through grows more than one it doesn't (counted in full from 1,000 possessions)."""
    yg, best = max(0, YOUNG - age), max(v0, v1, v2)
    u = 0.0 if r0.get('usg') is None else (r0['usg'] - 19) * min(1.0, r0['poss82'] / 1000)
    return [best, best * yg, (best - v0) if yg else 0.0, (best - v0) * yg, 0.0 if r0.get('usg') is None else 1.0, u, u * yg, u * rate]


def little(r0, r1, r2, age, dp, yrs):
    """How little he has played in three seasons (1.3; Adam, Dec 23, 2026: "we should probably lean on bigger samples"). A young man, a high pick or
    one in his third year who has hardly played was read as if he had simply not played yet: of those worth 50+ points over the next five
    seasons on fewer than 750 possessions, 450 since 1990, said 79 and gave 37. Not playing says something too. 1 at none, 0 from 2,000 possessions."""
    l = max(0.0, 1 - sum(r['poss82'] for r in (r0, r1, r2) if r) / ENOUGH)
    a, q = max(0, YOUNG - age), math.log(61 / dp) if dp and dp <= 60 else 0.0
    return [l, l * a, l * q, l * max(0, yrs - 1), l * a * q / 10]


@functools.lru_cache(None)
def injuries():
    """{season: {player: day}}: tore an ACL, Achilles or knee tendon and had not played since when the season ended (the Contract tab's list, 2010-11 on)."""
    p = os.path.join(HERE, '..', 'contract_value', 'injuries.json')
    return {int(y) + 1: {int(i): d for i, d in v.items()} for y, v in json.load(open(p))['torn'].items()}


def is_torn(pid, y, as_of='9999'):
    return injuries().get(y, {}).get(pid, '9999-99') < as_of if isinstance(pid, int) else False


TORN_PULL = 300                 # points: how much forecast it takes before the torn men's own record counts for half


def torn_shares(by, ks, T):
    """[the season he misses most of, every season after]: what men who tore an ACL, Achilles or knee tendon and were not back gave, as a share of
    what a healthy man like them is forecast to give, from seasons through T; pulled toward 1 by TORN_PULL. Two numbers on purpose (1.4). As
    inputs of each season's own model (1.2, 1.3) a tear was a different number of points for every season ahead, read off as few as three men at
    the far ones: Kevin Durant in July 2019 was forecast 111, 107, 49, 44, -29, 32. Each summer from 2014 on, forecast from earlier ones only: the
    miss falls from 54 to 40 points in the first season, from 63 to 49 in the fourth and fifth, from 48 to 35 past those."""
    got = [[0.0, 0.0], [0.0, 0.0]]
    for y, men in injuries().items():
        for pid in men:
            bp = by.get(pid, {})
            if y not in bp:
                continue
            x = np.array([feats(bp, y)])
            for k in range(1, K + 1):
                if y + k <= T and k in ks:
                    f = float(ks[k].predict(x)[1][0])
                    if f > 0:
                        got[k > 1][0] += f
                        got[k > 1][1] += bp[y + k][VKEY] if y + k in bp else 0.0
    return [min(1.0, round((a + TORN_PULL) / (f + TORN_PULL), 4)) for f, a in got]      # a tear never raises a forecast


def healthy(r0, r1, r2):
    """How good he is when he plays, apart from how much of last season he played (1.1). Until then a season's value was
    the only measure, so a star who missed one read as a player in decline: Kawhi Leonard after 9 games in 2017-18. Of
    players worth 80+ points a season when healthy who missed about half of the last one, 1.0 projected about 17
    points too few for the next season; out of sample (each season predicted from earlier ones only) this takes out most of it and
    lowers the error over every player.
      rate      value per 100 possessions over three seasons, each earlier one counting 0.7 of the next, pulled toward
                replacement by 800 possessions
      load      his fullest season of the three, in thousands of possessions
      rate x load, and rate x the possessions he fell short of it last season"""
    rs = (r0, r1, r2)
    v = sum(w * r[VKEY] for w, r in zip(RECENT, rs) if r)
    p = sum(w * r['poss82'] for w, r in zip(RECENT, rs) if r)
    rate, load = 100 * v / (p + PULL), max(r['poss82'] for r in rs if r) / 1000
    return [rate, load, rate * load * 10, rate * (load - r0['poss82'] / 1000) * 10]


RECENT, PULL = (1, 0.7, 0.49), 800
YOUNG = 27
ENOUGH = 2000                   # possessions; 1,000 and 3,500 tested, no better
OUT_MAX = 3                     # seasons out in a row the gap model has seen; longer ones are read as this
NAMES = ['v0', 'v1', 'v2', 'poss0', 'poss1', 'played1', 'played2', 'yrs', 'log_pick', 'undrafted', 'pre1979'] + \
        [f'{n}_{a}-{b}' for a, b in BANDS for n in ('age', 'v0xage')]
NAMES += ['rate3', 'load3', 'healthy', 'missed', 'best3', 'best3xyoung', 'drop', 'dropxyoung', 'has_usage', 'usage', 'usagexyoung', 'usagexrate',
               'little', 'littlexyoung', 'littlexpick', 'littlexyears', 'littlexyoungxpick']
GAP_NAMES = ['rate3', 'load3', 'healthy', 'age', 'past31', 'healthyxage', 'healthyxpast31', 'yrs', 'poss0', 'out', 'healthyxout']


def gap_feats(by_p, y, out):
    """A player last seen in season y who has sat out `out` whole seasons since."""
    r0 = by_p[y]
    r, load, h, _ = healthy(r0, by_p.get(y - 1), by_p.get(y - 2))
    a, h, q = (int(r0['age']) if r0['age'] is not None else 26) - 27, h / 100, min(out, OUT_MAX)
    return [r, load, h, a, max(a - 4, 0), h * a, h * max(a - 4, 0), min(12, sum(1 for yy in by_p if yy <= y)), r0['poss82'] / 1000, q, h * q]


def gap_pairs(by, k, last=LAST_COMPLETE):
    """Every player and every season he sat out (up to OUT_MAX running): what he gave k seasons after it."""
    X, inn, val, grp, meta = [], [], [], [], []
    for pid, bp in by.items():
        for y in bp:
            for out in range(1, OUT_MAX + 1):
                if y + out in bp or y + out + k > last:
                    break
                r = bp.get(y + out + k)
                X.append(gap_feats(bp, y, out)), inn.append(1 if r else 0), val.append(r[VKEY] if r else 0.0), grp.append(str(pid)), meta.append((pid, y, out))
    return np.array(X), np.array(inn), np.array(val), np.array(grp), meta


GAP_HP = (1.0, 30.0)            # its own regularization: few of its men come back


def pairs(by, k, last=LAST_COMPLETE):
    X, inn, val, grp, meta = [], [], [], [], []
    for pid, bp in by.items():
        for y in bp:
            if y + k > last:
                continue
            X.append(feats(bp, y))
            r = bp.get(y + k)
            inn.append(1 if r else 0)
            val.append(r[VKEY] if r else 0.0)
            grp.append(str(pid))
            meta.append((pid, y, bp[y]['age'], bp[y][VKEY]))
    return np.array(X), np.array(inn), np.array(val), np.array(grp), meta


class Model:
    def __init__(self, C=1.0, alpha=10.0):
        self.C, self.alpha = C, alpha

    def fit(self, X, inn, val):
        from sklearn.linear_model import LogisticRegression, Ridge
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-9
        Z = (X - self.mu) / self.sd
        self.clf = LogisticRegression(C=self.C, max_iter=2000).fit(Z, inn)
        m = inn == 1
        self.reg = Ridge(alpha=self.alpha).fit(Z[m], val[m])
        return self

    def predict(self, X):
        Z = (X - self.mu) / self.sd
        p = self.clf.predict_proba(Z)[:, 1]
        return p, p * self.reg.predict(Z)

    def dump(self):
        return {'mu': self.mu.tolist(), 'sd': self.sd.tolist(), 'logit_coef': self.clf.coef_[0].tolist(), 'logit_icpt': float(self.clf.intercept_[0]),
                'ridge_coef': self.reg.coef_.tolist(), 'ridge_icpt': float(self.reg.intercept_), 'C': self.C, 'alpha': self.alpha}


def choose(by):
    """Regularization by grouped CV on outcome seasons through 1999-2000 only."""
    best = {}
    for k in (1, 3):
        X, inn, val, grp, _ = pairs(by, k, last=2000)
        scores = {}
        for C in (0.01, 0.1, 1.0):
            for alpha in (1.0, 10.0, 100.0, 1000.0):
                err = []
                for tr, te in GroupKFold(5).split(X, val, grp):
                    m = Model(C, alpha).fit(X[tr], inn[tr], val[tr])
                    err.append(np.mean((m.predict(X[te])[1] - val[te]) ** 2))
                scores[(C, alpha)] = float(np.mean(err))
        best[k] = min(scores, key=scores.get)
    return best


def choose_and_keep():
    C, alpha = choose(table()[1])[1]
    keep_settings('proj', {'C': C, 'alpha': alpha})
    print(f'C={C}, alpha={alpha} in {SETTINGS}')


def evaluate():
    rows, by = table()
    hp, now = choose(by), settings('proj')
    C, alpha = now['C'], now['alpha']                # what fit uses; model_settings.json is changed by 'choose' alone
    rep = [f'{VERSION}: regularization C={C}, alpha={alpha}. Grouped CV on outcomes through 1999-2000 picks {hp[1]} now (k=3: {hp[3]})', '']
    rep.append('Out of sample, split by player (5 folds), 1979-80 to 2025-26. RMSE in points (82-game footing); zero when out of the league.')
    rep.append(f"{'k':>2} {'pairs':>7} {'model':>7} {'same as last yr':>15} {'better by':>9} {'Brier in-league':>15} {'base Brier':>10}")
    by_age = {}
    for k in range(1, K + 1):
        X, inn, val, grp, meta = pairs(by, k)
        pred = np.zeros(len(val)); pin = np.zeros(len(val))
        for tr, te in GroupKFold(5).split(X, val, grp):
            m = Model(C, alpha).fit(X[tr], inn[tr], val[tr])
            pin[te], pred[te] = m.predict(X[te])
        base = np.array([mm[3] for mm in meta])
        rm, rb = math.sqrt(np.mean((pred - val) ** 2)), math.sqrt(np.mean((base - val) ** 2))
        br = np.mean((pin - inn) ** 2); bb = np.mean((inn.mean() - inn) ** 2)
        rz = math.sqrt(np.mean(val ** 2)); corr = float(np.corrcoef(pred, val)[0, 1])
        rep.append(f'{k:>2} {len(val):>7} {rm:>7.1f} {rb:>15.1f} {1 - rm / rb:>8.0%} {br:>15.3f} {bb:>10.3f}   zero: {rz:6.1f} ({1 - rm / rz:4.0%})  r {corr:.2f}')
        if k == 1:
            for a, b in BANDS:
                idx = [i for i, mm in enumerate(meta) if mm[2] is not None and a <= int(mm[2]) <= b]
                if idx:
                    by_age[(a, b)] = (len(idx), math.sqrt(np.mean((pred[idx] - val[idx]) ** 2)), math.sqrt(np.mean((base[idx] - val[idx]) ** 2)), float(np.mean(val[idx])))
            # error by value tier (where the model is weakest)
            tiers = [(-999, 0), (0, 50), (50, 150), (150, 300), (300, 9999)]
            tier_rows = []
            for lo, hi in tiers:
                idx = [i for i, mm in enumerate(meta) if lo <= mm[3] < hi]
                tier_rows.append((lo, hi, len(idx), math.sqrt(np.mean((pred[idx] - val[idx]) ** 2)), float(np.mean(pred[idx] - val[idx]))))
    rep += ['', 'Next season (k=1) by age:', f"{'age':>7} {'n':>6} {'model':>7} {'same as last yr':>15} {'mean actual':>11}"]
    for (a, b), (n, rm, rb, mv) in by_age.items():
        rep.append(f'{str(a) + "-" + str(b if b < 99 else "+"):>7} {n:>6} {rm:>7.1f} {rb:>15.1f} {mv:>11.1f}')
    rep += ['', 'Next season by last season\'s value (bias = mean predicted minus actual):', f"{'value in t':>12} {'n':>6} {'RMSE':>7} {'bias':>7}"]
    for lo, hi, n, rm, bias in tier_rows:
        rep.append(f'{str(lo) + " to " + str(hi):>12} {n:>6} {rm:>7.1f} {bias:>7.1f}')
    open(os.path.join(OUT, 'proj_eval.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


def fit_all():
    rows, by = table()
    hp = settings('proj')
    os.makedirs(os.path.join(OUT, 'models'), exist_ok=True)
    only = os.environ.get('GM_FIT_ONLY')            # the yearly refit writes just the new version; old ones never change
    for T in ([int(only)] if only else range(1985, LAST_COMPLETE + 1)):
        ver = {'version': f'{VERSION}@{T}', 'fit_through_season_end': T, 'features': NAMES, 'k': {}, 'torn': None, 'gap_features': GAP_NAMES, 'gap': {}}
        ks = {}
        for k in range(1, K + 1):
            X, inn, val, grp, _ = pairs(by, k, last=T)
            if len(val) < 200:
                continue
            ks[k] = Model(hp['C'], hp['alpha']).fit(X, inn, val)
            ver['k'][k] = dict(ks[k].dump(), n=len(val))
            X, inn, val, grp, _ = gap_pairs(by, k, last=T)
            if inn.sum() >= 20:
                ver['gap'][k] = dict(Model(*GAP_HP).fit(X, inn, val).dump(), n=len(val))
        ver['torn'] = torn_shares(by, ks, T)
        json.dump(ver, open(os.path.join(OUT, 'models', f'proj_{T}.json'), 'w'))
    print('versions', LAST_COMPLETE - 1985 + 1)


if __name__ == '__main__':
    {'eval': evaluate, 'fit': fit_all, 'choose': choose_and_keep}[sys.argv[1] if len(sys.argv) > 1 else 'eval']()
