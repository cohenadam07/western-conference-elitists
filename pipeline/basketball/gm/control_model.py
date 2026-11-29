"""
control_model.py — expected control: the chance a team still controls a player in each of the next ten seasons (one rule
for every spell; Adam, Nov 29 2026). In season k after the day:
  * 1 while the contract in force on the day runs (control.json.gz; a contract follows the player through trades);
  * after it, the product of yearly keep rates: the chance he is still with whoever holds his contract chain in season
    y+1 given he was in season y, and given he is in the league then (the projection already carries the chance he is
    not). Trades pass the chain on; signing elsewhere, a sign-and-trade, a waiver or a release ends it;
  * where the contract is not on file (or draft rights are unsigned), the same keep rates fitted with contract length
    left out: the average control curve by years ahead, given his value, age and service.
Both models are fitted on 2005-06 on from what was known on the day (the point-in-time projection, age, seasons in the
league, seasons since he last signed as a free agent, eligibility for restricted free agency when the contract ends).

    python3 control_model.py            build the samples, validate out of sample, fit -> control_model.json, out/control_validation.json
"""
import bisect, collections, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm5 as G                     # noqa: E402
import salary_slots as SAL          # noqa: E402
GR = G.GR
H = 10
FIRST, LAST = 2006, 2027            # contract-era seasons (end years); 2027: who holds him today
MODEL = os.path.join(HERE, 'control_model.json')
NBA = {(r['id'], r['y']): r for r in json.load(open(os.path.join(HERE, 'out', 'model_seasons.json')))}
_YRS = collections.defaultdict(list)
for (_i, _y_) in NBA:
    _YRS[_i].append(_y_)
for _v in _YRS.values():
    _v.sort()
# a season's opener, and whether he was in the league that season (season totals: GR.SHARE, by his own id)
OPENER = {int(s[:4]) + 1: min(v[0] for v in t.values() if v) for s, t in G.G.items() if any(t.values())}
PLAYED = set(GR.VAL)
EVENTS = collections.defaultdict(list)
for _e in GR.E:
    if _e['asset'].startswith('player:'):
        EVENTS[_e['asset']].append(_e)
for _v in EVENTS.values():
    _v.sort(key=lambda e: e['date'])
MOVE = ('trade', 'sale', 'expansion')
OUT_ = ('waive', 'release', 'lapsed (inferred)', 'retired')
SNT = collections.defaultdict(list)
for _d in G.D:
    if _d['type'] == 'sign-and-trade':
        for _a in (_d.get('in') or []) + (_d.get('out') or []):
            SNT[_a].append(_d['agreed'])


def row_on(aid, team, day):
    """His control row with that team on the day (salary_slots), or None."""
    br, t = aid[7:], SAL._team(team, SAL._y(day))
    rows = [r for r in SAL._data()['control'].get(br, []) if r['team'] == t and r['date'] <= day]
    return rows[-1] if rows else None


def contract(aid, team, day):
    """(seasons left under contract counting day's season, eligible for restricted free agency at its end); (None, False)
    where it is not on file. No later contract counts: a right to match is the keep rate's business now."""
    if not SAL.AVAILABLE:
        return None, False
    left, r = SAL._control_on(aid[7:], SAL._team(team, SAL._y(day)), day)
    if left is None:
        return None, False
    if left == 0 and r.get('two_way_from') and r['date'] <= day:
        left = 1 if SAL._y(day) == int(r['season'][:4]) + 1 else 0
    return left, bool(r.get('rights_after'))


def chain(aid, team, day):
    """Who really held him: the first season (end year) the chain no longer controls at its opener, or None if it still
    does; and the holder at each opener. A trade passes the chain on, unless his contract had ended (a sign-and-trade)."""
    cur, out, res = team, False, {}
    ev = [e for e in EVENTS[aid] if e['date'] >= day and e['kind'] not in ('repair', 'opening', 'drafted')]
    i = 0
    for y in range(GR.season_of(day), LAST + 1):
        op = OPENER.get(y)
        if op is None:
            break
        while i < len(ev) and ev[i]['date'] < op:
            e = ev[i]; i += 1
            if e['kind'] in MOVE and e['from'] == cur:
                fa = f'{y - 1}-07-01'
                if e['kind'] == 'trade' and fa <= e['date'] < op:
                    left, _ = contract(aid, cur, e['date'])
                    if left == 0 or any(abs(_days(e['date']) - _days(z)) <= 3 for z in SNT.get(aid, [])):
                        return y, res                       # his contract was over: a sign-and-trade
                cur = e['to']
            elif e['kind'] in OUT_ and e['from'] == cur:
                out = True
            elif e['kind'] in ('sign', 're-sign'):
                if e['to'] == cur:
                    out = False
                else:
                    return y, res
            elif e['kind'] == 'claim' and e['to'] != cur:
                return y, res
        if out:
            return y, res
        res[y] = cur
    return None, res


def _days(d):
    import datetime as dt
    return dt.date.fromisoformat(d).toordinal()


def years_in(pid, y):
    """Seasons in the league before season y."""
    return bisect.bisect_left(_YRS.get(pid, []), y)


def age_in(pid, y):
    ys = [(abs(z - y), NBA[(pid, z)]['age'] + (y - z)) for z in _YRS.get(pid, []) if NBA[(pid, z)].get('age') is not None]
    return min(ys)[1] if ys else None


def tenure(aid, day):
    """Seasons, counting day's, since he last joined as a free agent (or was drafted): a trade or a re-signing keeps the
    count, as Bird rights do (cba_rules bird_rights)."""
    j = None
    for e in EVENTS[aid]:
        if e['date'] > day:
            break
        if e['kind'] in ('sign', 'drafted', 'claim', 'opening') or j is None:
            j = e['date']
    return max(1, GR.season_of(day) - GR.season_of(j) + 1) if j else 1


NAMES = ['one', 'rv', 'v+', 'v75+', 'v200+', 'age', 'age31+', 'age35+', 'yos', 'yos4-', 'bird1', 'bird2', 'rfa', 'rfa*rv', 'j0', 'j0*rv', 'j1', 'j2', 'j3', 'k', 'bird1*j0', 'bird2*j0', 'age*rv']
UNAMES = ['one', 'rv', 'v+', 'v75+', 'v200+', 'age', 'age31+', 'age35+', 'yos', 'yos4-', 'k1', 'k2', 'k3', 'k4', 'k', 'yos4-*k1', 'k1*rv', 'age*rv']


def feats(v, age, yos, k, j=None, bird=3, rfa=False):
    """One season-to-season step. v: projected value in the season stepped into (as of the day); age and yos then; k:
    years ahead; j: seasons since the contract ended (0: the step over its end); None: contract not known."""
    rv = math.copysign(math.sqrt(abs(v)), v) / 10
    a = (age - 27) / 5
    base = [1.0, rv, float(v > 5), max(0, v - 75) / 100, max(0, v - 200) / 100, a, max(0, age - 31) / 5, max(0, age - 35) / 5,
            min(yos, 15) / 10, float(yos <= 4)]
    if j is None:
        return base + [float(k == 1), float(k == 2), float(k == 3), float(k == 4), k / 10, float(yos <= 4 and k == 1), float(k == 1) * rv, a * rv]
    j0 = float(j == 0)
    return base + [float(bird == 1), float(bird == 2), float(rfa and j == 0), float(rfa and j == 0) * rv, j0, j0 * rv, float(j == 1), float(j == 2), float(j == 3),
                   k / 10, float(bird == 1) * j0, float(bird == 2) * j0, a * rv]


def predict(coef, X):
    z = np.asarray(X) @ np.asarray(coef)
    return 1 / (1 + np.exp(-z))


# ------------------------------------------------------------------ samples
def samples(y0, y1, known=True):
    """One row per (player, season opener, step ahead): what was known on the day and whether the chain held."""
    q = [(OPENER[y], t) for y in range(y0, y1 + 1) if y in OPENER for t in sorted({e['to'] for e in GR.E if e['to'] not in GR.NON_TEAM})]
    HO = G.holdings(q)
    A, U = [], []
    for (d, team), assets in HO.items():
        y = GR.season_of(d)
        for aid in assets:
            if not aid.startswith('player:'):
                continue
            pid = GR.pid_of(aid)
            vid = GR.vid_of(aid)
            if not _YRS.get(pid) or not any((vid, z) in PLAYED for z in range(y, y + H)):
                continue
            s, _ = G.asset_seasons(aid, d)
            if not s:
                continue
            broke, _ = chain(aid, team, d)
            L, rfa = contract(aid, team, d) if known else (None, False)
            age, yos, ten = age_in(pid, y), years_in(pid, y), tenure(aid, d)
            if age is None:
                continue
            for k in range(1, H):
                z = y + k
                if z > LAST:
                    break
                if broke is not None and broke < z:
                    break                                    # out of the chain before this step
                if (vid, z) not in PLAYED:                   # not in the league that season: no outcome
                    continue
                kept = not (broke is not None and broke == z)
                v = s.get(z, 0.0)
                U.append((aid, y, z, feats(v, age + k, yos + k, k), kept, v, k, None, sum(s.get(x, 0) for x in range(z, z + 1))))
                if L is not None and L >= 1 and k >= L:
                    j = k - L
                    A.append((aid, y, z, feats(v, age + k, yos + k, k, j, min(3, ten + L - 1), rfa), kept, v, k, j, 0))
    return A, U


def logit(X, y, c=1.0):
    """Ridge logistic by Newton's method (no sklearn)."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    b = np.zeros(X.shape[1]); R = np.eye(X.shape[1]) * c; R[0, 0] = 0
    for _ in range(60):
        p = 1 / (1 + np.exp(-X @ b))
        g = X.T @ (y - p) - R @ b
        step = np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + R, g)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b


def ll(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6); y = np.asarray(y, float)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def deciles(y, p):
    y, p = np.asarray(y, float), np.asarray(p)
    o = np.argsort(p, kind='stable')
    return [(len(ix), round(float(p[ix].mean()), 3), round(float(y[ix].mean()), 3)) for ix in np.array_split(o, 10)]


_M = None


def model():
    global _M
    if _M is None:
        m = json.load(open(MODEL))
        _M = {'known': np.array(m['known']['coef']), 'unknown': np.array(m['unknown']['coef'])}
    return _M


def weights(aid, team, day):
    """{season: weight} for the ten seasons from day's: 1 under contract, then the keep rates (see the top)."""
    y0 = GR.season_of(day)
    pid = GR.pid_of(aid)
    s, _ = G.asset_seasons(aid, day)
    L, rfa = contract(aid, team, day)
    if SAL.unsigned_rights(aid, day, team):
        L = None
    age, yos, ten = age_in(pid, y0), years_in(pid, y0), tenure(aid, day)
    age = 22 if age is None else age
    w, out = 1.0, {}
    for k in range(H):
        z = y0 + k
        if L is None:
            if k:
                w *= float(predict(model()['unknown'], [feats(s.get(z, 0.0), age + k, yos + k, k)])[0])
        elif k >= L:
            w *= float(predict(model()['known'], [feats(s.get(z, 0.0), age + k, yos + k, max(k, 1), k - L, min(3, max(1, ten + L - 1)), rfa)])[0])
        out[z] = w
    return out


# a first-round pick's rookie deal, seasons (cba_rules rookie_term_1995, _1999, _2005); none before the 1995 draft
def rookie_term(year):
    return None if year < 1995 else 3 if year <= 1997 else 4


def pick_weights(aid, day):
    """A pick not yet used: 1 until it conveys and through its first-round rookie deal (then eligible for restricted
    free agency), then the keep rates, at the pick model's value; a second-rounder, or a first before 1995, from the
    draft on at the contract-unknown rates. The man taken is 22 in his first season."""
    a = GR.A.get(aid, {})
    y0, s = GR.season_of(day), G.asset_seasons(aid, day)[0]
    first = (a.get('year') or y0) + 1
    L = rookie_term(a.get('year') or 0) if (a.get('round') or 1) == 1 else None
    w, out = 1.0, {}
    for z in range(y0, y0 + H):
        n = z - first                       # seasons since his first
        if n >= 1 and (L is None or n >= L):
            f = feats(s.get(z, 0.0), 22 + n, n, min(n, H - 1), None if L is None else n - L, 3, True)
            w *= float(predict(model()['known' if L is not None else 'unknown'], [f])[0])
        out[z] = w
    return out


def pending(team, day):
    """Free agents whose contracts ended June 30 and who have signed nowhere by `day` (July and August only): the team
    still had its chance to keep them, and the ledger, which knows who left, has already dropped the ones who did."""
    if day[5:7] not in ('07', '08'):
        return []
    cut, out = f'{day[:4]}-06-15', []
    for aid, ev in EVENTS.items():
        e = next((x for x in reversed(ev) if x['date'] < day), None)
        if e and e['kind'] == 'lapsed (inferred)' and e['from'] == team and e['date'] >= cut:
            out.append(aid)
    return out


def value(assets, team, day, rate=0.05):
    """The at-the-time value of what a team held: {asset: expected controlled value}."""
    y0, out = GR.season_of(day), {}
    for aid in list(assets) + [a for a in pending(team, day) if a not in set(assets)]:
        s, _ = G.asset_seasons(aid, day)
        if not s:
            continue
        w = weights(aid, team, day) if aid.startswith('player:') else pick_weights(aid, day)
        out[aid] = sum(v * w[z] / (1 + rate) ** (z - y0) for z, v in s.items() if z in w)
    return out


# ------------------------------------------------------------------ validation (out of sample: earlier seasons fit, later tested)
SPLIT = 2017                        # fit: steps into seasons before it, from openers before it; test: openers from it on


def report(S, cut, kx, stop=None, c=3.0):
    """Fit on steps completed before `cut`, test on days from `cut` on (kx: the index the yearly base rate is kept by)."""
    tr = [r for r in S if r[2] < cut]
    te = [r for r in S if r[1] >= cut and (stop is None or r[1] < stop)]
    b = logit([r[3] for r in tr], [r[4] for r in tr], c)
    yt = np.array([r[4] for r in te], float)
    p = predict(b, [r[3] for r in te])
    base = np.full(len(te), np.mean([r[4] for r in tr]))
    by = collections.defaultdict(list)
    [by[min(r[kx], 4)].append(r[4]) for r in tr]
    step = np.array([np.mean(by[min(r[kx], 4)]) for r in te])
    v = np.array([max(r[5], 0.0) for r in te])
    return {'fit': len(tr), 'test': len(te), 'rate_fit': round(float(base[0]), 3), 'rate_test': round(float(yt.mean()), 3),
            'log_loss': round(ll(yt, p), 4), 'log_loss_constant': round(ll(yt, base), 4), 'log_loss_by_year': round(ll(yt, step), 4),
            'mean_predicted': round(float(p.mean()), 3), 'value_weighted': [round(float((p * v).sum() / v.sum()), 3), round(float((yt * v).sum() / v.sum()), 3)],
            'deciles': deciles(yt, p)}


def curve(A, U, cut, hold=None):
    """The whole ten-season curve, not one step: predicted against actual control k seasons ahead, test days only."""
    bk = logit([r[3] for r in A if r[2] < cut], [r[4] for r in A if r[2] < cut], 3.0)
    bu = logit([r[3] for r in U if r[2] < cut], [r[4] for r in U if r[2] < cut], 3.0)
    return bk, bu


def main():
    A, U = samples(FIRST, LAST - 1)
    out = {'known': report(A, SPLIT, 7), 'unknown': report(U, SPLIT, 6),
           'rolling': {str(c): {'known': {k: v for k, v in report(A, c, 7, c + 4).items() if k != 'deciles'},
                                'unknown': {k: v for k, v in report(U, c, 6, c + 4).items() if k != 'deciles'}} for c in (2012, 2016, 2020, 2022)}}
    json.dump({'version': 'control-1.0', 'fit_on': [FIRST, LAST], 'ridge': 3.0,
               'known': {'names': NAMES, 'rows': len(A), 'coef': [round(float(x), 5) for x in logit([r[3] for r in A], [r[4] for r in A], 3.0)]},
               'unknown': {'names': UNAMES, 'rows': len(U), 'coef': [round(float(x), 5) for x in logit([r[3] for r in U], [r[4] for r in U], 3.0)]}},
              open(MODEL, 'w'), indent=1)
    json.dump(out, open(os.path.join(HERE, 'out', 'control_validation.json'), 'w'), indent=1)
    return out


if __name__ == '__main__':
    print(json.dumps(main(), indent=None))
