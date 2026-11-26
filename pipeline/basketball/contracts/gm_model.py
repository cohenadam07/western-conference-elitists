"""gm_model.py — Module 6: the market model behind the cost-adjusted grade (Adam, Nov 25 2026). Light: about a minute.

Every negotiated signing since 2005-06 on GM Savant's ledger, with the value GM Savant projected for each of its
seasons on the signing day (gm_market.projected_at_signing), the player's age and position, and the contract's
length. Each contract-season predicts pay as a share of that season's cap. Three models:
  line        the era line in use until now: share = floor + price x projected value (pooled).
  regression  share = a_t + p_t x projected value + age + age^2 + length + contract year (+ position, kept only if
              it lowers out-of-sample error); a_t and p_t are the signing summer's own market (the 2016 cap-spike
              summer is its own), shrunk toward the pooled values by a ridge penalty.
  comps       the five nearest contracts by projected value, age and length, nearer summers weighted more; the
              prediction is their pay share in the same contract year (else their average).
Out of sample, two ways, for every signing summer from 2008-09:
  forecast    trained on earlier summers only: a summer's own market is unknown.
  grading     trained on earlier summers plus the other contracts of the same summer (five folds), never the
              contract itself or anything later: what the market that summer paid for such a player.
Fit rows: verified salaries, negotiated (no rookie-scale or minimum season), max deals left out (they sit at a
ceiling). Max deal: a first season at or within a dollar of the max for his years of service. Seasons that belong
to an extension are not the signing's: a first-round pick's rookie-deal seasons, and seasons from a salary jump of
more than 25%.

The grade (per season): (the chosen model's predicted pay, uncapped, minus actual pay) / that season's marginal
price (dollars per point from the regression's p_t), summed over the contract. "What the market would pay" is the
same prediction capped at his max and floored at his minimum, for context. Each graded contract keeps its five
closest comparable contracts (the comps search) so the tab can show them.

    python3 gm_model.py      -> data/gm_feed/market_model.json, data/gm_feed/contract_grades.json
"""
import contextlib
import io
import json
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm_market as M  # noqa: E402

OUT = os.path.join(HERE, 'data', 'gm_feed')
FIRST = '2005-06'
TEST_FROM = '2008-09'
POS = ('Guard', 'Wing', 'Big')
RNG = np.random.default_rng(11)


def season_year(s):
    return int(s[:4])


# ------------------------------------------------------------------ the contracts
def build(T):
    SN = M.snapshot_index()
    M.live_projection({'br_id': '', 'seasons': [], 'date': '2010-07-01'})      # loads GM Savant's projection module
    rows = json.load(open(os.path.join(M.GM_OUT, 'model_seasons.json')))
    by_pid = defaultdict(list)
    for r in rows:
        by_pid[r['id']].append(r)
    rookie = {}
    for b in T.FIRST_PICK:
        hist = sorted({(r['season'], r['team']): r for r in T.HIST_BY.get(b, []) if r['cap_hit']
                       and not (r.get('detail') or {}).get('dead_money')}.values(), key=lambda r: r['season'])
        rk = T.rookie_deal(b, hist)
        if rk and 'seasons' in rk:
            rookie[b] = {s for s, _, _ in rk['seasons']}
    cur = defaultdict(list)
    for c in T.CUR['contracts']:
        if c.get('br_id') and c.get('date_signed') and c.get('years'):
            cur[c['br_id']].append(c)
    name = {r['br_id']: r['player'] for r in T.HIST}
    out = []
    import datetime as dt
    for sg in M.signed_seasons(T):
        if sg['date'] < f'{FIRST[:4]}-07-01':
            continue
        seasons = [r for r in sg['seasons'] if r['season'] not in rookie.get(sg['br_id'], set())]   # extension split
        if not seasons:
            continue
        sg = {**sg, 'seasons': seasons}
        pr = M.projected_at_signing(sg, SN)
        if pr is None:
            continue
        pid = (M._PID or {}).get(sg['br_id'])
        hist = sorted((r for r in by_pid.get(pid, []) if r['y'] <= season_year(sg['start'])), key=lambda r: r['y'])
        if not hist:
            continue
        last = hist[-1]
        age = last['age'] + (season_year(sg['start']) + 1 - last['y'])
        length = next((c['years'] for c in cur.get(sg['br_id'], [])
                       if abs((dt.date.fromisoformat(c['date_signed']) - dt.date.fromisoformat(sg['date'])).days) <= 30), None) \
            or len(seasons)
        s0 = seasons[0]['season']
        yos = sum(1 for x in T.yos_seasons(sg['br_id']) if x < s0)
        mx = M.max_for(s0, yos)
        max_deal = bool(mx and seasons[0]['cap_hit'] and seasons[0]['cap_hit'] >= mx - 1)
        rows_k = []
        for k, r in enumerate(seasons):
            s = r['season']
            c = M.cap(s)
            if not c or s not in pr or not r['cap_hit'] or (r.get('detail') or {}).get('dead_money'):
                continue
            det = r.get('detail') or {}
            rows_k.append({'season': s, 'k': k + 1, 'pay': r['cap_hit'], 'share': r['cap_hit'] / c, 'cap': c,
                           'proj': pr[s], 'verified': r['verification'] in M.VERIFIED and not det.get('two_way'),
                           'rule_set': M.rule_set([r]), 'yos': yos + k})
        if not rows_k:
            continue
        out.append({'player': name.get(sg['br_id'], sg['br_id']), 'br_id': sg['br_id'], 'team': sg['team'], 'date': sg['date'],
                    'summer': sg['start'], 'age': round(float(age), 1), 'pos': last.get('pos'), 'length': int(length),
                    'max_deal': max_deal, 'proj_mean': float(np.mean([x['proj'] for x in rows_k])), 'rows': rows_k})
    return out


def fit_rows(cs):
    return [(c, r) for c in cs if not c['max_deal'] for r in c['rows'] if r['verified'] and not r['rule_set']]


# ------------------------------------------------------------------ models
SUMMERS = None


SQUARE = False      # a squared projection term: tested out of sample in main(), kept only if it lowers the error


def design(pairs, use_pos, summers):
    """Columns: 1, proj, age, age^2, length, k, [Wing, Big], then per summer: intercept and proj slope (penalised)."""
    base, extra = [], []
    idx = {s: i for i, s in enumerate(summers)}
    for c, r in pairs:
        a = (c['age'] - 27) / 4
        row = [1.0, r['proj'] / 100, a, a * a, c['length'] / 5, r['k'] / 5] + ([max(r['proj'], 0) ** 2 / 1e4] if SQUARE else [])
        if use_pos:
            row += [float(c['pos'] == 'Wing'), float(c['pos'] == 'Big')]
        base.append(row)
        e = np.zeros(2 * len(summers))
        if c['summer'] in idx:
            e[2 * idx[c['summer']]] = 1.0
            e[2 * idx[c['summer']] + 1] = r['proj'] / 100
        extra.append(e)
    return np.array(base), np.array(extra)


class Regression:
    def __init__(self, use_pos=False, lam=2.0):
        self.use_pos, self.lam = use_pos, lam

    def fit(self, pairs):
        self.summers = sorted({c['summer'] for c, _ in pairs})
        B, E = design(pairs, self.use_pos, self.summers)
        X = np.hstack([B, E])
        y = np.array([r['share'] for _, r in pairs])
        pen = np.r_[np.zeros(B.shape[1]), np.full(E.shape[1], self.lam)]
        self.beta = np.linalg.solve(X.T @ X + np.diag(pen) + 1e-9 * np.eye(X.shape[1]), X.T @ y)
        self.nb = B.shape[1]
        return self

    def predict(self, pairs):
        B, E = design(pairs, self.use_pos, self.summers)
        return np.hstack([B, E]) @ self.beta

    def price(self, summer, proj=0.0):
        """d share / d point at his projection: the pooled slope plus the summer's own (0 for a summer it has not
        seen), plus the squared term's slope where it is kept."""
        p = self.beta[1] / 100
        if summer in self.summers:
            p += self.beta[self.nb + 2 * self.summers.index(summer) + 1] / 100
        if SQUARE:
            p += 2 * self.beta[6] * max(proj, 0) / 1e4
        return p


class Line:
    def fit(self, pairs):
        x = np.array([r['proj'] for _, r in pairs])
        y = np.array([r['share'] for _, r in pairs])
        self.b, _ = M.ols(x, y)
        return self

    def predict(self, pairs):
        return np.array([self.b[0] + self.b[1] * r['proj'] for _, r in pairs])


class Comps:
    K = 5

    def fit(self, pairs):
        by = defaultdict(list)
        for c, r in pairs:
            by[id(c)].append((c, r))
        self.pool = [v[0][0] for v in by.values()]
        self.rows = {id(c): {r['k']: r['share'] for _, r in v} for v in by.values() for c in [v[0][0]]}
        F = np.array([[c['proj_mean'], c['age'], c['length']] for c in self.pool])
        self.mu, self.sd = F.mean(0), F.std(0) + 1e-9
        self.F = (F - self.mu) / self.sd
        self.yr = np.array([season_year(c['summer']) for c in self.pool])
        return self

    def nearest(self, c):
        f = (np.array([c['proj_mean'], c['age'], c['length']]) - self.mu) / self.sd
        d = np.sqrt(((self.F - f) ** 2).sum(1)) + 0.15 * np.abs(self.yr - season_year(c['summer']))
        same = np.array([p is c or (p['br_id'] == c['br_id'] and p['date'] == c['date']) for p in self.pool])
        d[same] = np.inf
        idx = np.argsort(d)[:self.K]
        return [(self.pool[i], float(d[i])) for i in idx if np.isfinite(d[i])]

    def predict(self, pairs):
        out, cache = [], {}
        for c, r in pairs:
            if id(c) not in cache:
                cache[id(c)] = self.nearest(c)
            nb = cache[id(c)]
            w = np.array([1 / (dd + 0.05) for _, dd in nb])
            v = np.array([self.rows[id(p)].get(r['k'], np.mean(list(self.rows[id(p)].values()))) for p, _ in nb])
            out.append(float(w @ v / w.sum()) if len(nb) else np.nan)
        return np.array(out)


# ------------------------------------------------------------------ out-of-sample
def oos(cs, make, protocol):
    """Predictions for every fit row of every summer from TEST_FROM, trained the protocol's way."""
    rows = fit_rows(cs)
    summers = sorted({c['summer'] for c in cs if c['summer'] >= TEST_FROM})
    preds = {}
    for s in summers:
        earlier = [p for p in rows if p[0]['summer'] < s]
        test_c = [c for c in cs if c['summer'] == s]
        if protocol == 'forecast':
            m = make().fit(earlier)
            for c in test_c:
                pr = [p for p in rows if p[0] is c]
                if pr:
                    for (cc, r), v in zip(pr, m.predict(pr)):
                        preds[(id(cc), r['k'])] = v
        else:
            folds = {id(c): i % 5 for i, c in enumerate(sorted(test_c, key=lambda c: RNG.random()))}
            for f in range(5):
                train = earlier + [p for p in rows if p[0]['summer'] == s and folds.get(id(p[0])) != f]
                m = make().fit(train)
                pr = [p for p in rows if p[0]['summer'] == s and folds.get(id(p[0])) == f]
                if pr:
                    for (cc, r), v in zip(pr, m.predict(pr)):
                        preds[(id(cc), r['k'])] = v
    return preds


def score(cs, preds):
    e, d = [], []
    for c, r in fit_rows(cs):
        v = preds.get((id(c), r['k']))
        if v is None or not np.isfinite(v):
            continue
        e.append(v - r['share'])
        d.append(abs(v - r['share']) * r['cap'])
    e = np.array(e)
    return {'rows': len(e), 'rmse_share': round(float(np.sqrt((e ** 2).mean())), 4),
            'mae_share': round(float(np.abs(e).mean()), 4), 'median_abs_dollars': int(np.median(d)),
            'bias_share': round(float(e.mean()), 4)}


def by_era(cs, preds):
    out = {}
    for a, b, lab in M.ERAS:
        if b < FIRST:
            continue
        sub = [c for c in cs if a <= c['summer'] <= b]
        out[lab] = score(sub, preds)['rmse_share'] if fit_rows(sub) else None
    return out


# ------------------------------------------------------------------ grades
def grade(T, cs, chosen_preds, reg_preds_model, comps_by_contract):
    table_min = M.min_for
    out = []
    for c in cs:
        rows = []
        for r in c['rows']:
            v = chosen_preds.get((id(c), r['k']))
            if v is None or not np.isfinite(v):
                continue
            m = reg_preds_model.get(c['summer'])
            price = (m.price(c['summer'], r['proj']) if m else None)
            if not price or price <= 0:
                continue
            pred = v * r['cap']
            pts = (pred - r['pay']) / (price * r['cap'])
            hi, lo = M.max_for(r['season'], r['yos']), table_min(r['season'], r['yos'])
            ctx = min(pred, hi) if hi else pred
            ctx = max(ctx, lo) if lo else ctx
            floored = max(pred, lo) if lo else pred
            rows.append({'season': r['season'], 'pay': r['pay'], 'projected': round(r['proj'], 1),
                         'grade_floored_at_minimum': round((floored - r['pay']) / (price * r['cap']), 1),
                         'predicted_pay': int(round(pred)), 'market_would_pay': int(round(ctx)),
                         'price_per_point': int(round(price * r['cap'])), 'grade': round(pts, 1)})
        if rows:
            out.append({'player': c['player'], 'br_id': c['br_id'], 'team': c['team'], 'signed': c['date'], 'age': c['age'],
                        'pos': c['pos'], 'length': c['length'], 'max_deal': c['max_deal'], 'seasons': rows,
                        'pay': sum(x['pay'] for x in rows), 'predicted_pay': sum(x['predicted_pay'] for x in rows),
                        'market_would_pay': sum(x['market_would_pay'] for x in rows),
                        'grade': round(sum(x['grade'] for x in rows), 1),
                        'grade_floored_at_minimum': round(sum(x['grade_floored_at_minimum'] for x in rows), 1),
                        'comps': comps_by_contract.get(id(c), [])})
    return out


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    cs = build(T)
    print(f'contracts since {FIRST}: {len(cs)} | max deals {sum(c["max_deal"] for c in cs)} | fit rows {len(fit_rows(cs))}')
    models = {'line': Line, 'regression': lambda: Regression(False), 'regression + position': lambda: Regression(True),
              'comps': Comps}
    res, preds = {}, {}
    for proto in ('grading', 'forecast'):
        for name, mk in models.items():
            p = oos(cs, mk, proto)
            preds[(name, proto)] = p
            res[f'{name} | {proto}'] = {**score(cs, p), 'by_era_rmse': by_era(cs, p)}
            print(f'{proto:9} {name:22}', res[f'{name} | {proto}'])
    grading = {k.split(' | ')[0]: v['rmse_share'] for k, v in res.items() if k.endswith('grading')}
    use_pos = grading['regression + position'] < grading['regression']
    # the summer prices' shrinkage, chosen out of sample (grading protocol)
    lam_err = {lam: score(cs, oos(cs, lambda: Regression(use_pos, lam), 'grading'))['rmse_share'] for lam in (10, 30, 100, 300)}
    LAM = min(lam_err, key=lam_err.get)
    grading['regression + position' if use_pos else 'regression'] = lam_err[LAM]
    print('ridge penalty by out-of-sample error:', lam_err, '-> lambda', LAM)
    global SQUARE
    SQUARE = True
    sq_err = score(cs, oos(cs, lambda: Regression(use_pos, LAM), 'grading'))['rmse_share']
    SQUARE = sq_err < lam_err[LAM]
    print('squared projection term: error', sq_err, 'vs', lam_err[LAM], '-> kept' if SQUARE else '-> dropped')
    if SQUARE:
        grading['regression + position' if use_pos else 'regression'] = sq_err
    cand = {'regression + position' if use_pos else 'regression': None, 'comps': None, 'line': None}
    best = min(cand, key=lambda k: grading[k])
    print('position kept:', use_pos, '| chosen:', best)
    # per-summer models for the marginal price (the grading protocol's training set: earlier + the same summer)
    rows = fit_rows(cs)
    reg = {}
    for s in sorted({c['summer'] for c in cs}):
        reg[s] = Regression(use_pos, LAM).fit([p for p in rows if p[0]['summer'] <= s])
    # predictions for every contract-season (fit rows and the rest: max deals, unverified, minimum seasons), the
    # grading way: earlier summers plus the same summer's other contracts
    allp = {}
    for s in sorted({c['summer'] for c in cs}):
        test_c = [c for c in cs if c['summer'] == s]
        folds = {id(c): i % 5 for i, c in enumerate(test_c)}
        for f in range(5):
            train = [p for p in rows if p[0]['summer'] < s or (p[0]['summer'] == s and folds.get(id(p[0])) != f)]
            if len(train) < 50:
                continue
            m = (Comps() if best == 'comps' else Line() if best == 'line' else Regression(use_pos, LAM)).fit(train)
            pr = [(c, r) for c in test_c if folds[id(c)] == f for r in c['rows']]
            if pr:
                for (cc, r), v in zip(pr, m.predict(pr)):
                    allp[(id(cc), r['k'])] = v
    comps = {}
    for s in sorted({c['summer'] for c in cs}):
        pool = [p for p in rows if p[0]['summer'] <= s]
        if len(pool) < 50:
            continue
        cm = Comps().fit(pool)
        for c in cs:
            if c['summer'] == s:
                comps[id(c)] = [{'player': p['player'], 'team': p['team'], 'signed': p['date'], 'age': p['age'], 'length': p['length'],
                                 'projected_per_season': round(p['proj_mean'], 1),
                                 'pay_per_season': int(np.mean([r['pay'] for r in p['rows']])), 'distance': round(d, 2)}
                                for p, d in cm.nearest(c)[:5]]
    G = grade(T, cs, allp, reg, comps)
    seas = [x['grade'] for g in G for x in g['seasons']]
    print('graded', len(G), 'contracts |', len(seas), 'seasons | mean grade per season', round(float(np.mean(seas)), 1),
          '| overpays', round(float(np.mean([g['grade'] < 0 for g in G])), 3),
          '| floored at minimum: mean', round(float(np.mean([x['grade_floored_at_minimum'] for g in G for x in g['seasons']])), 1),
          'overpays', round(float(np.mean([g['grade_floored_at_minimum'] < 0 for g in G])), 3))
    os.makedirs(OUT, exist_ok=True)
    json.dump({'note': __doc__.split('    python3')[0].strip(), 'out_of_sample': res, 'position_kept': use_pos, 'chosen': best,
               'ridge_lambda': LAM, 'ridge_lambda_oos_rmse': lam_err, 'squared_term_kept': SQUARE,
               'marginal_price_by_summer': {s: int(round(m.price(s) * M.cap('2026-27'))) for s, m in reg.items()}},
              open(os.path.join(OUT, 'market_model.json'), 'w'), indent=1)
    json.dump({'model': best, 'contracts': G}, open(os.path.join(OUT, 'contract_grades.json'), 'w'))
    G.sort(key=lambda g: g['grade'])
    f = lambda g: (f"{g['player']} | {g['team']} {g['signed'][:4]} | {g['seasons'][0]['season']}-{g['seasons'][-1]['season'][5:]} "
                   f"({len(g['seasons'])}) | {g['grade']:+.0f} | pay ${g['pay'] / 1e6:.1f}M vs predicted ${g['predicted_pay'] / 1e6:.1f}M "
                   f"| market would pay ${g['market_would_pay'] / 1e6:.1f}M{' | max' if g['max_deal'] else ''} | comps: "
                   + ', '.join(f"{x['player']} {x['signed'][:4]}" for x in g['comps'][:3]))
    print('TOP 10 SURPLUS')
    for i, g in enumerate(G[::-1][:10]):
        print(i + 1, '|', f(g))
    print('TOP 10 OVERPAY')
    for i, g in enumerate(G[:10]):
        print(i + 1, '|', f(g))


if __name__ == '__main__':
    main()
