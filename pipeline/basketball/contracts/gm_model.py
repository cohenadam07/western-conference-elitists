"""gm_model.py — Module 6: the market model behind the cost-adjusted grade (Adam, Nov 25 2026). Light: about a minute.

Every negotiated signing since 2005-06 on GM Savant's ledger, with the value GM Savant projected for each of its
seasons on the signing day (gm_market.projected_at_signing), the player's age and position, and the contract's
length. Each contract-season predicts pay as a share of that season's cap. Three models:
  line        the era line in use until now: share = floor + price x projected value (pooled).
  regression  share = a_t + p_t x projected value + age + age^2 + length + contract year + the share of the offense he
              carries (CARRY below) (+ position, kept only if it lowers out-of-sample error); a_t and p_t are the signing summer's own market (the 2016 cap-spike
              summer is its own), shrunk toward the pooled values by a ridge penalty.
  comps       the five nearest contracts by projected value, age and length, nearer summers weighted more; the
              prediction is their pay share in the same contract year (else their average).
  tobit       the regression with max deals as censored observations: a max salary means the market would pay at
              least that, not exactly that (Adam, Nov 25). The one of the two that misses the next summers' pay by less, max
              deals and extensions counted, is used (B484).
Out of sample, two ways, for every signing summer from 2008-09:
  forecast    trained on earlier summers only: a summer's own market is unknown.
  grading     trained on earlier summers plus the other contracts of the same summer (five folds; the grade itself leaves
              out one contract at a time), never the contract itself or anything later: what the market that summer paid for such a player.
Fit rows: verified salaries, negotiated (no rookie-scale or minimum season), max deals left out (they sit at a
ceiling). Max deal: a first season at or within a dollar of the max for his years of service. Seasons that belong
to an extension are not the signing's: a first-round pick's rookie-deal seasons, and seasons from a salary jump of
more than 25%.

The grade (per season): (the chosen model's predicted pay, floored at his minimum salary and uncapped above, minus
actual pay) / that season's marginal price (dollars per point from the model's p_t), summed over the contract.
Rookie-scale seasons are left out: the draft grade already counts that value. Minimum deals stay in. Known gap:
LeBron James's 2021 extension is not on file and raised him within one contract's limits, so his 2018 signing
counts 2022-23. "What the market would pay" is the
same prediction capped at his max and floored at his minimum, for context. Each graded contract keeps its five
closest comparable contracts (the comps search) so the tab can show them.

Seasons to come (B457, Dec 22, 2026). Every season on file counts, not only those played: until then a deal running past
the last finished season was graded on part of its pay, and an extension that had not started on none of it. A season
whose cap is not set is priced on the league's projection, and after the last projection on the cap's average growth over
the last ten set seasons. An option or a guarantee still open counts as the side that holds it would use it, on what was
projected the day he signed: a team option no worse than zero, a player option no better, a mutual option zero, and a
season not fully guaranteed no worse than its guaranteed money. A season past the five the projection covers is left out
('not_projected'). The models are still fitted on finished seasons, plus the season in progress for deals signed for it.
'grade_turned_out' covers the seasons finished so far.

    python3 gm_model.py      -> data/gm_feed/market_model.json, data/gm_feed/contract_grades.json (needs GM_CACHE, the game
                                tables; GM Savant's nightly rebuild runs it into its own out/: ../gm/contract_grades.py)
"""
import contextlib
import io
import json
import os
import sys
import zlib
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm_market as M  # noqa: E402

OUT = os.path.join(HERE, 'data', 'gm_feed')
FIRST = '2005-06'
TEST_FROM = '2008-09'
POS = ('Guard', 'Wing', 'Forward', 'Center')           # the first is what the others are measured against
RNG = np.random.default_rng(11)


def season_year(s):
    return int(s[:4])


# ------------------------------------------------------------------ who carries the offense
# Dec 24, 2026 (B508): two men projected for the same value are not paid the same when the offense runs through one of them, and the model
# read that as an overpay. Each deal now carries his usage over the average at his position, from the three seasons finished before he signed,
# possessions of last season counted in full and each one before at FADE, held toward the average by THIN possessions of it. It enters twice,
# so that carrying more can cost more than carrying less saves. Trained on earlier summers only, the next summer's pay is missed by
# 0.0480 of the cap against 0.0553 without it, by less in each of the 19 signing years, and by less on max deals, extensions and everyone else
# taken apart. THIN from 300 to 2,500, FADE from 0.4 to 0.8, a squared term, or a change with age or contract year: all within 0.0003.
FADE, THIN = 0.6, 1000
CARRY = True


def position_usage(by_pid):
    """{(season's end year, position): the average usage there, by possessions}"""
    t = defaultdict(lambda: [0.0, 0.0])
    for rs in by_pid.values():
        for r in rs:
            if r.get('usg') is not None:
                t[(r['y'], r['pos'])][0] += r['usg'] * r['poss']
                t[(r['y'], r['pos'])][1] += r['poss']
    return {k: a / b for k, (a, b) in t.items() if b}


def carried(rs, date, usual):
    """His usage over his position's on the day he signed: only seasons finished by then (a season ends before June here; 2019-20 ran to October)."""
    last = int(date[:4]) - (date[5:7] < '06')
    w = [(r['poss'] * FADE ** (last - r['y']), r['usg'] - usual[(r['y'], r['pos'])]) for r in rs if last - 3 < r['y'] <= last and r.get('usg') is not None and r['poss']]
    return sum(a * b for a, b in w) / (sum(a for a, _ in w) + THIN)


def carried_in(r, usual):
    """The same over one season he went on to play."""
    return r['poss'] * (r['usg'] - usual[(r['y'], r['pos'])]) / (r['poss'] + THIN) if r and r.get('usg') is not None and r['poss'] else 0.0


# ------------------------------------------------------------------ the contracts
def build(T):
    SN = M.snapshot_index()
    M.live_projection({'br_id': '', 'seasons': [], 'date': '2010-07-01'})      # loads GM Savant's projection module
    by_pid = defaultdict(list)
    for p_, ys in M._SNM.BY.items():
        by_pid[p_] = list(ys.values())
    usual = position_usage(by_pid)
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
    signed = M.signed_seasons(T)
    deals = signed + extensions(T, signed)
    ahead(T, deals)
    for sg in deals:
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
        yos += max(0, season_year(s0) - season_year(M.nxt(max([M.LAST_DONE, *T.yos_seasons(sg['br_id'])]))))      # the seasons between now and its start
        mx = bound(M.max_for, s0, yos)
        max_deal = bool(mx and seasons[0]['cap_hit'] and seasons[0]['cap_hit'] >= mx - 1)
        rows_k, beyond, went = [], [], {r['y']: r for r in by_pid[pid]}
        for k, r in enumerate(seasons):
            s = r['season']
            y = season_year(s) + 1
            c = cap_ahead(s)
            if s > M.LAST_DONE and s not in pr and r['cap_hit']:
                beyond.append(s)
            if not c or s not in pr or not r['cap_hit'] or (r.get('detail') or {}).get('dead_money'):
                continue
            det = r.get('detail') or {}
            rm = det.get('rule_match') or []
            rows_k.append({'season': s, 'k': k + 1, 'pay': r['cap_hit'], 'share': r['cap_hit'] / c, 'cap': c,
                           'proj': pr[s], 'realized': M._PID.g.VAL.get((M._PID.g.vid_of(f"player:{sg['br_id']}"), y), 0.0) if s <= M.LAST_DONE else None, 'verified': r['verification'] in M.VERIFIED and not det.get('two_way'),
                           'rule_set': M.rule_set([r]), 'yos': yos + k,
                           'carry_done': None if s > M.LAST_DONE else carried_in(went.get(y), usual),
                           'games_done': went[y]['gp'] / went[y]['team_games'] if y in went else 0.0,
                           'ahead': s > M.LAST_DONE, 'open': still_open(r), 'guaranteed': r.get('guaranteed'),
                           'rookie_scale': any(m.startswith('rookie scale') for m in rm),
                           'minimum': any(m.startswith('minimum') for m in rm)})
        if not rows_k:
            continue
        out.append({'player': name.get(sg['br_id'], sg['br_id']), 'br_id': sg['br_id'], 'team': sg['team'], 'date': sg['date'], 'kind': sg.get('kind', 'signing'),
                    'summer': sg['start'], 'age': round(float(age), 1), 'pos': last.get('pos'), 'length': int(length),
                    'carry': round(carried(by_pid[pid], sg['date'], usual), 3), 'max_deal': max_deal, 'proj_mean': float(np.mean([x['proj'] for x in rows_k])), 'rows': rows_k,
                    'not_projected': beyond})
    return out


def cap_ahead(s):
    """A season's cap: set, else the league's projection, else the last of those grown at the average yearly rate of the
    last ten set caps."""
    if M.cap(s):
        return M.cap(s)
    if not CAPS:
        proj = {k: v['salary_cap'] for k, v in json.load(open(os.path.join(HERE, 'data', 'cap_projections.json')))['seasons'].items()}
        done = sorted(k for k in M.TH if M.cap(k))
        CAPS.update(proj=proj, set=done[-1], last=max([done[-1], *proj]), growth=(M.cap(done[-1]) / M.cap(done[-11])) ** 0.1)
    if s in CAPS['proj']:
        return CAPS['proj'][s]
    base = CAPS['last']
    return int(round((CAPS['proj'].get(base) or M.cap(base)) * CAPS['growth'] ** (season_year(s) - season_year(base)))) if s > base else None


CAPS = {}


def bound(fn, s, yos):
    """max_for or min_for a season; one with no figures yet at the last set season's share of the cap."""
    v = fn(s, yos)
    if v or s <= M.LAST_DONE:
        return v
    last = max(k for k in M.TH if M.cap(k))
    v = fn(last, yos)
    return int(round(v / M.cap(last) * cap_ahead(s))) if v else None


def still_open(r):
    """What can still end this season's pay: 'player', 'team' or 'mutual' option, 'guarantee', or None. The season in
    progress is settled."""
    if r['season'] <= M.nxt(M.LAST_DONE):
        return None
    return r.get('option') or ('guarantee' if str(r.get('guarantee') or '').startswith(('not', 'partially')) else None)


def counted(g, r, per_point):
    """A season's grade as it counts: an open option or guarantee as the side that holds it would use it."""
    if r['open'] == 'team':
        return max(0.0, g)
    if r['open'] == 'player':
        return min(0.0, g)
    if r['open'] == 'mutual':
        return 0.0
    if r['open'] == 'guarantee':
        return max(-(r['guaranteed'] or 0) / per_point, g)
    return g


def ahead(T, deals):
    """Adds the seasons to come to each deal, in place, and the deals that start after the last finished season: which
    seasons from the control feed (a contract's seasons, through any trade), what they pay from the current contracts."""
    import datetime as dt
    pay = {}
    for c in T.CUR['contracts']:
        for r in c['seasons']:
            if c.get('br_id') and r['season'] > M.LAST_DONE and r['cap_hit'] and not r['dead_money'] and not r['two_way']:
                pay[(c['br_id'], r['season'], r['team'])] = {**r, 'nba_id': c.get('nba_id'),
                                                            'detail': {**(r['detail'] or {}), 'rule_match': as_list((r['detail'] or {}).get('rule_match'))}}
    day = dt.date.fromisoformat
    near = lambda a, b: abs((day(a) - day(b)).days) <= 7
    signs = {b: [e for e in evs if e['kind'] in ('sign', 're-sign') and e.get('contract') in M.SIGN_KINDS] for b, evs in T.LEDGER.items()}
    for b, rs in M.control_rows().items():
        for r in rs:
            if r['status'] != 'available' or not r.get('through') or r['through'] <= M.LAST_DONE:
                continue
            rows = {}
            for k, t in enumerate(r['teams']):
                x = pay.get((b, M.nxt(r['season'], k), t))
                if x:
                    rows[x['season']] = x
            if not rows:
                continue
            mine = [sg for sg in deals if sg['br_id'] == b and sg['team'] == r['team'] and near(sg['date'], r['date'])]
            if mine:                                      # a deal already running: its seasons to come follow on
                sg = mine[0]
                s = M.nxt(sg['seasons'][-1]['season'])
                while s in rows and len(sg['seasons']) < 6 and s > M.LAST_DONE:
                    sg['seasons'] = sg['seasons'] + [rows[s]]
                    s = M.nxt(s)
                continue
            if r['season'] <= M.LAST_DONE or r['season'] not in rows:
                continue
            ext = r.get('event') == 'extension (GM Savant record)'
            if not ext and not any(near(e['date'], r['date']) and tm(e['to']) == r['team'] for e in signs.get(b, [])):
                continue                                  # a draft pick's deal, a two-way, a waiver claim, or a date nobody recorded
            deals.append({'br_id': b, 'team': r['team'], 'date': r['date'], 'start': r['season'], 'seasons': [rows[s] for s in sorted(rows)],
                          'max_deal': False, **({'kind': 'extension'} if ext else {})})


def tm(code):
    return {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}.get(code, code)


def as_list(x):
    return x if isinstance(x, list) else [x] if x else []


def extensions(T, signed):
    """Extensions on GM Savant's record (the ledger has none), with the seasons they own (the control feed's row: through
    any trade). Graded by the model; the fit is the signings'."""
    import datetime as dt
    have = {(s['br_id'], s['team']): [] for s in signed}
    for s in signed:
        have[(s['br_id'], s['team'])].append(dt.date.fromisoformat(s['date']))
    out = []
    for b, rs in M.control_rows().items():
        rows = {(r['season'], r['team']): r for r in T.HIST_BY.get(b, [])}
        for r in rs:
            if r.get('event') != 'extension (GM Savant record)' or r['status'] != 'available':
                continue
            d = dt.date.fromisoformat(r['date'])
            if any(abs((x - d).days) <= 7 for x in have.get((b, r['team']), [])):
                continue
            seq = []
            for k, t in enumerate(r['teams']):
                s = M.nxt(r['season'], k)
                if s > M.LAST_DONE or (s, t) not in rows:
                    break
                seq.append(rows[(s, t)])
            if seq:
                out.append({'br_id': b, 'team': r['team'], 'date': r['date'], 'start': r['season'], 'seasons': seq, 'kind': 'extension',
                            'max_deal': False})
    return out


def fit_rows(cs, censored=False):
    """Verified, negotiated contract-seasons; with censored, max deals too (their pay only bounds the market's)."""
    new = M.nxt(M.LAST_DONE)                              # the season in progress: only for the deals signed for it
    return [(c, r) for c in cs if c['kind'] == 'signing' and (censored or not c['max_deal']) for r in c['rows'] if r['verified'] and not r['rule_set']
            and (not r['ahead'] or r['season'] == new == c['rows'][0]['season'])]


# ------------------------------------------------------------------ models
SUMMERS = None


# A star premium (Adam, Dec 22 2026): the price of a point may bend. Each build tries a straight line, a squared term and a
# steeper stretch between STAR's two projections (where the straight line pays 8% and 25% of the cap), each trained on earlier
# summers only, and keeps the one that misses least on what comes next, max deals and extensions included (bend_error). Until
# then a bend was judged on negotiated deals alone, where stars barely appear, and dropped.
STAR = (35.0, 307.0)
SHAPE = None        # None, 'square' or 'star': chosen in main()


def bend(proj):
    """The extra term at a projection."""
    if SHAPE == 'square':
        return max(proj, 0) ** 2 / 1e4
    lo, hi = STAR
    return min(max(proj - lo, 0), hi - lo) / 100


def design(pairs, use_pos, summers):
    """Columns: 1, proj, age, age^2, length, k, [the bend], [usage over his position's, and the part above it], [Wing, Forward, Center], then per summer: intercept and proj slope (penalised)."""
    base, extra = [], []
    idx = {s: i for i, s in enumerate(summers)}
    for c, r in pairs:
        a = (c['age'] - 27) / 4
        row = [1.0, r['proj'] / 100, a, a * a, c['length'] / 5, r['k'] / 5] + ([bend(r['proj'])] if SHAPE else [])
        if CARRY:
            row += [c['carry'] / 10, max(c['carry'], 0) / 10]
        if use_pos:
            if c['pos'] is not None and c['pos'] not in POS:                  # B612: "Big" was split in two and this went on asking for it
                raise ValueError(f"a position the price does not know: {c['pos']}")
            row += [float(c['pos'] == p) for p in POS[1:]]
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

    def price(self, summer):
        """d share / d point: the pooled slope plus the summer's own (0 for a summer it has not seen). Asked of a straight
        line only (predict_all)."""
        p = self.beta[1] / 100
        if summer in self.summers:
            p += self.beta[self.nb + 2 * self.summers.index(summer) + 1] / 100
        return p


class Tobit(Regression):
    """The regression with max deals as censored observations (Adam, Nov 25): a max salary says the market would
    pay at least that, not exactly that. Maximum likelihood, normal errors, the same ridge penalty on the summers'
    own terms (scaled by the error variance, as least squares has it)."""
    def fit(self, pairs):
        from scipy.optimize import minimize
        from scipy.special import log_ndtr
        self.summers = sorted({c['summer'] for c, _ in pairs})
        B, E = design(pairs, self.use_pos, self.summers)
        X = np.hstack([B, E])
        y = np.array([r['share'] for _, r in pairs])
        cen = np.array([c['max_deal'] for c, _ in pairs])
        nb = B.shape[1]
        self.nb = nb
        pen = np.r_[np.zeros(nb), np.full(E.shape[1], self.lam)]
        b0 = np.linalg.solve(X.T @ X + np.diag(pen) + 1e-9 * np.eye(X.shape[1]), X.T @ y)
        s0 = np.log(np.std(y - X @ b0) + 1e-6)

        def f(theta):
            b, ls = theta[:-1], theta[-1]
            sg = np.exp(ls)
            mu = X @ b
            z = (y - mu) / sg
            u, c = ~cen, cen
            ll_u = -0.5 * z[u] ** 2 - ls
            w = -z[c]                                   # (pay - mu) / sigma, censored from above at pay
            lc = log_ndtr(-w)                           # log P(latent >= pay)
            h = np.exp(np.minimum(-0.5 * w ** 2 - 0.5 * np.log(2 * np.pi) - lc, 50.0))   # inverse Mills, kept finite
            P = 0.5 * (pen * b * b).sum() / sg ** 2
            val = -(ll_u.sum() + lc.sum()) + P
            gb = -(X[u].T @ (z[u] / sg)) - (X[c].T @ (h / sg)) + pen * b / sg ** 2
            gl = -((z[u] ** 2 - 1).sum() + (h * w).sum()) - 2 * P
            return val, np.r_[gb, gl]
        r = minimize(f, np.r_[b0, s0], jac=True, method='L-BFGS-B', options={'maxiter': 500})
        self.beta, self.sigma = r.x[:-1], float(np.exp(r.x[-1]))
        return self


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
DRAWS = 5                                                 # the choice of position and ridge is the average over this many draws of the folds


def fold(c, draw=0):
    """Which of five groups a contract is held out with when the models are compared. By its own name, so a deal added or corrected leaves the
    others' groups alone."""
    return zlib.crc32(f"{c['br_id']}|{c['team']}|{c['date']}|{draw}".encode()) % 5


def oos(cs, make, protocol, censored=False, draw=0):
    """Predictions for every fit row of every summer from TEST_FROM, trained the protocol's way (censored: max deals
    in the training data as censored rows; the scored rows are the same either way)."""
    rows = fit_rows(cs, censored)
    summers = sorted({c['summer'] for c in cs if c['summer'] >= TEST_FROM})
    preds = {}
    for s in summers:
        earlier = [p for p in rows if p[0]['summer'] < s]
        test_c = [c for c in cs if c['summer'] == s]
        if protocol == 'forecast':
            m = make().fit(earlier)
            for c in test_c:
                pr = [p for p in rows if p[0] is c and not c['max_deal']]
                if pr:
                    for (cc, r), v in zip(pr, m.predict(pr)):
                        preds[(id(cc), r['k'])] = v
        else:
            folds = {id(c): fold(c, draw) for c in test_c}
            for f in range(5):
                train = earlier + [p for p in rows if p[0]['summer'] == s and folds.get(id(p[0])) != f]
                m = make().fit(train)
                pr = [p for p in rows if p[0]['summer'] == s and folds.get(id(p[0])) == f and not p[0]['max_deal']]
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


LEVEL = 0.0002                                            # two shapes this close are the same: the star stretch stays, so a grade doesn't jump on a night's data


def shape_kept(bends):
    """The shape that misses least, but the star stretch unless another beats it by more than LEVEL."""
    best = min(bends, key=bends.get)
    return 'star' if bends['star'] - bends[best] <= LEVEL else best


def bend_error(cs, shape, lam, use_pos, make=None, censored=True):
    """How far the model (the tobit unless another is given) misses each summer's pay, trained on the summers before it: signings and
    extensions, max deals too, the prediction held to the most the player could be paid (a max deal is missed only from below).
    -> (root mean squared miss as a share of the cap, {contract-season: squared miss})."""
    global SHAPE
    was, SHAPE = SHAPE, shape
    try:
        rows, fit = fit_rows(cs, True), fit_rows(cs, censored)
        ext = [(c, r) for c in cs if c['kind'] == 'extension' for r in c['rows'] if r['verified'] and not r['rule_set'] and not r['rookie_scale'] and not r['ahead']]
        miss = {}
        for s in sorted({c['summer'] for c in cs if c['summer'] >= TEST_FROM}):
            test = [p for p in rows + ext if p[0]['summer'] == s]
            if not test:
                continue
            for (c, r), v in zip(test, (make or Tobit)(use_pos, lam).fit([p for p in fit if p[0]['summer'] < s]).predict(test)):
                hi = bound(M.max_for, r['season'], r['yos'])
                top = r['share'] if c['max_deal'] else hi / r['cap'] if hi else np.inf
                miss[(c['br_id'], c['date'], r['season'])] = float((min(v, top) - r['share']) ** 2)
    finally:
        SHAPE = was
    return float(np.sqrt(np.mean(list(miss.values())))), miss


def by_era(cs, preds):
    out = {}
    for a, b, lab in M.ERAS:
        if b < FIRST:
            continue
        sub = [c for c in cs if a <= c['summer'] <= b]
        out[lab] = score(sub, preds)['rmse_share'] if fit_rows(sub) else None
    return out


# ------------------------------------------------------------------ grades
def deal_type(c, r):
    return 'max' if c['max_deal'] else 'minimum' if r['minimum'] else 'negotiated'


def predict_all(cs, make, censored):
    """Every contract-season predicted the grading way: earlier summers plus every other contract of the same summer. Each contract is left out by itself:
    until B500 they were held out in five random groups, and which group a man fell in moved his grade, by as much as 250 points."""
    rows = fit_rows(cs, censored)
    allp = {}
    for s in sorted({c['summer'] for c in cs}):
        test_c = [c for c in cs if c['summer'] == s]
        early, same = [p for p in rows if p[0]['summer'] < s], [p for p in rows if p[0]['summer'] == s]
        inside, whole = {id(p[0]) for p in same}, None
        for c in test_c:
            train = early + [p for p in same if p[0] is not c]
            if len(train) < 50:
                continue
            if id(c) in inside:
                m = make().fit(train)
            else:                                           # not in the fit (an extension, a minimum deal): one model does for all of them
                m = whole = whole or make().fit(train)
            pr = [(c, r) for r in c['rows']]
            if pr:
                for (cc, r), v in zip(pr, m.predict(pr)):
                    allp[(id(cc), r['k'])] = v
    # what a point costs overall (it turns a dollar gap into points: what that money buys elsewhere): the straight line's, for
    # everyone. The bend's own slope is near zero for a bench player, and would turn a small overpay into thousands. Usage stays out of it too:
    # what a point costs is asked of the whole market, not of men who carry the same load.
    global SHAPE, CARRY
    was, SHAPE, CARRY = (SHAPE, CARRY), None, False
    try:
        price = {s: make().fit([p for p in rows if p[0]['summer'] <= s]) for s in sorted({c['summer'] for c in cs})}
    finally:
        SHAPE, CARRY = was
    return allp, price


def load_share(u, m):
    """What the model pays for carrying that much of the offense, as a share of the cap."""
    i = 6 + bool(SHAPE)                                    # after 1, proj, age, age^2, length, k and the bend (design)
    return float(m.beta[i] * u / 10 + m.beta[i + 1] * max(u, 0) / 10) if CARRY else 0.0


def grade(cs, preds, price_model, comps_by_contract, load_model=None):
    """Per season: (predicted pay floored at his minimum, uncapped above, minus actual pay) / the marginal price;
    rookie-scale seasons left out (the draft grade counts them). "What the market would pay": the prediction capped
    at his max and floored at his minimum. As it turned out, what he went on to produce stands in for the projection, and the share of the
    offense he went on to carry, over the games he played (against what the market's men play), for the one he had carried."""
    out = []
    played = [r['games_done'] for c, r in fit_rows(cs, True) if not r['ahead']]
    usual_games = sum(played) / len(played) if played else 1.0
    for c in cs:
        rows = []
        for r in c['rows']:
            v = preds.get((id(c), r['k']))
            if v is None or not np.isfinite(v) or r['rookie_scale']:
                continue
            m = price_model.get(c['summer'])
            price = m.price(c['summer']) if m else None
            if not price or price <= 0:
                continue
            hi, lo = bound(M.max_for, r['season'], r['yos']), bound(M.min_for, r['season'], r['yos'])
            pred = v * r['cap']
            pred = max(pred, lo) if lo else pred                       # the market can pay no less than his minimum
            ctx = min(pred, hi) if hi else pred
            after = 0.0                                                # points: the load he went on to carry, less the one he was paid for
            if load_model and r['carry_done'] is not None:
                then = (v + load_share(r['carry_done'], load_model) * r['games_done'] / usual_games - load_share(c['carry'], load_model)) * r['cap']
                after = ((max(then, lo) if lo else then) - pred) / (price * r['cap'])
            rows.append({'season': r['season'], 'type': deal_type(c, r), 'pay': r['pay'], 'projected': round(r['proj'], 1), 'realized': None if r['realized'] is None else round(r['realized'], 1),
                         **({'load_after': round(after, 1)} if r['realized'] is not None else {}),
                         'predicted_pay': int(round(pred)), 'market_would_pay': int(round(ctx)),
                         'price_per_point': int(round(price * r['cap'])), 'grade': round(counted((pred - r['pay']) / (price * r['cap']), r, price * r['cap']), 1),
                         **({'to_come': True} if r['ahead'] else {}), **({'open': r['open']} if r['open'] else {})})
        done = [x for x in rows if x['realized'] is not None]
        if rows:
            out.append({'player': c['player'], 'br_id': c['br_id'], 'team': c['team'], 'signed': c['date'], 'kind': c['kind'], 'age': c['age'],
                        'pos': c['pos'], 'length': c['length'], 'carry': c['carry'], 'max_deal': c['max_deal'], 'seasons': rows,
                        'pay': sum(x['pay'] for x in rows), 'predicted_pay': sum(x['predicted_pay'] for x in rows),
                        'market_would_pay': sum(x['market_would_pay'] for x in rows),
                        'grade': round(sum(x['grade'] for x in rows), 1),
                        # as it turned out: the same, with what he went on to produce in place of the projection
                        'grade_turned_out': round(sum(x['grade'] + x['realized'] - x['projected'] + x['load_after'] for x in done), 1) if done else None,
                        'seasons_done': len(done), **({'not_projected': c['not_projected']} if c['not_projected'] else {}),
                        'comps': comps_by_contract.get(id(c), [])})
    return out


def by_type(G):
    out = {}
    for t in ('negotiated', 'minimum', 'max'):
        v = [x['grade'] for g in G for x in g['seasons'] if x['type'] == t]
        out[t] = {'seasons': len(v), 'mean': round(float(np.mean(v)), 1) if v else None,
                  'median': round(float(np.median(v)), 1) if v else None}
    return out


RULES = 2                                                 # what the grade counts: 2 since B457 (every season on file, not only those finished)


def main(OUT=OUT):
    global SHAPE, CARRY
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    cs = build(T)
    print(f'contracts since {FIRST}: {len(cs)} | max deals {sum(c["max_deal"] for c in cs)} | fit rows {len(fit_rows(cs))}'
          f' | censored max-deal rows {len(fit_rows(cs, True)) - len(fit_rows(cs))}')
    models = {'line': (Line, False), 'comps': (Comps, False)}
    res = {}
    for proto in ('grading', 'forecast'):
        for name, (mk, cen) in models.items():
            p = oos(cs, mk, proto, cen)
            res[f'{name} | {proto}'] = {**score(cs, p), 'by_era_rmse': by_era(cs, p)}
    miss = lambda mk: round(float(np.mean([score(cs, oos(cs, mk, 'grading', draw=d))['rmse_share'] for d in range(DRAWS)])), 5)
    pos_err = {up: miss(lambda up=up: Regression(up, 30)) for up in (False, True)}
    use_pos = pos_err[True] < pos_err[False]
    lam_err = {lam: miss(lambda lam=lam: Regression(use_pos, lam)) for lam in (10, 30, 100, 300)}
    LAM = min(lam_err, key=lam_err.get)
    bends = {k or 'straight': round(bend_error(cs, k, LAM, use_pos)[0], 5) for k in (None, 'square', 'star')}
    best_bend = shape_kept(bends)
    SHAPE = None if best_bend == 'straight' else best_bend
    CARRY = False
    load = {'without': round(bend_error(cs, SHAPE, LAM, use_pos)[0], 5)}
    CARRY = True
    load['with'] = bends[best_bend]
    CARRY = load['with'] < load['without']
    print('who carries the offense: next summers missed by', load, '-> counted' if CARRY else '-> left out')
    print('position', pos_err, '| ridge', lam_err, '-> lambda', LAM, '| shape of the price, next summers missed by', bends, '-> kept', best_bend)
    cands = {'regression': (lambda: Regression(use_pos, LAM), False), 'tobit (max deals censored)': (lambda: Tobit(use_pos, LAM), True)}
    for proto in ('grading', 'forecast'):
        for name, (mk, cen) in cands.items():
            p = oos(cs, mk, proto, cen)
            res[f'{name} | {proto}'] = {**score(cs, p), 'by_era_rmse': by_era(cs, p)}
    for k, v in res.items():
        print(f'{k:42}', {x: v[x] for x in ('rmse_share', 'median_abs_dollars', 'bias_share')}, v['by_era_rmse'])
    comps = {}
    rows = fit_rows(cs)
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
    graded = {}
    for name, (mk, cen) in cands.items():
        allp, price = predict_all(cs, mk, cen)
        G = grade(cs, allp, price, comps, mk().fit(fit_rows(cs, cen)))
        graded[name] = (G, price)
        print(f'{name}: graded {len(G)} | by deal type {by_type(G)} | overpays {np.mean([g["grade"] < 0 for g in G]):.3f}')
    # B484: judged on every deal it grades. Until Dec 23, 2026 the test left max deals and extensions out, where the plain regression, which has never
    # seen a max deal, is at its worst: it could win by .0007 there and price every star too low.
    whole = {n: round(bend_error(cs, SHAPE, LAM, use_pos, mk, cen)[0], 5) for n, mk, cen in
             (('regression', Regression, False), ('tobit (max deals censored)', Tobit, True))}
    best = min(whole, key=whole.get)
    print('next summers missed by, max deals and extensions counted', whole)
    G, price = graded[best]
    bt = by_type(G)
    print('chosen:', best, '| max-deal mean', bt['max']['mean'], '(well below zero: kept as it is)' if (bt['max']['mean'] or 0) < -50 else '')
    os.makedirs(OUT, exist_ok=True)
    json.dump({'note': __doc__.split('    python3')[0].strip(), 'out_of_sample': res, 'position_kept': use_pos, 'chosen': best,
               'ridge_lambda': LAM, 'ridge_lambda_oos_rmse': lam_err, 'price_shape': best_bend, 'price_shape_oos_rmse': bends, 'carry_oos_rmse': load, 'carry_kept': CARRY, 'chosen_on_oos_rmse': whole,
               'by_deal_type': {k: by_type(v[0]) for k, v in graded.items()},
               'marginal_price_by_summer': {s: int(round(m.price(s) * M.cap('2026-27'))) for s, m in price.items()},
               'known_gap': "LeBron James's 2021 extension (2022-23 on) is not on file and raised him within one contract's limits, "
                            "so his 2018 signing's grade counts 2022-23"},
              open(os.path.join(OUT, 'market_model.json'), 'w'), indent=1)
    json.dump({'model': best, 'rules': RULES, 'as_of': T.AS_OF, 'contracts': G}, open(os.path.join(OUT, 'contract_grades.json'), 'w'))
    G.sort(key=lambda g: g['grade'])
    f = lambda g: (f"{g['player']} | {g['team']} {g['signed'][:4]} | {g['seasons'][0]['season']}-{g['seasons'][-1]['season'][5:]} "
                   f"({len(g['seasons'])}) | {g['grade']:+.0f} | pay ${g['pay'] / 1e6:.1f}M vs predicted ${g['predicted_pay'] / 1e6:.1f}M "
                   f"| market would pay ${g['market_would_pay'] / 1e6:.1f}M{' | max' if g['max_deal'] else ''}")
    print('TOP 10 SURPLUS')
    for i, g in enumerate(G[::-1][:10]):
        print(i + 1, '|', f(g))
    print('TOP 10 OVERPAY')
    for i, g in enumerate(G[:10]):
        print(i + 1, '|', f(g))
    TO = sorted((g for g in G if g['grade_turned_out'] is not None), key=lambda g: g['grade_turned_out'])
    f2 = lambda g: f"{g['player']} | {g['team']} {g['signed'][:4]} {g['kind']} | {len(g['seasons'])} seasons | turned out {g['grade_turned_out']:+.0f} | at signing {g['grade']:+.0f} | pay ${g['pay'] / 1e6:.1f}M"
    print('AS IT TURNED OUT, TOP 10')
    for i, g in enumerate(TO[::-1][:10]):
        print(i + 1, '|', f2(g))
    print('AS IT TURNED OUT, BOTTOM 10')
    for i, g in enumerate(TO[:10]):
        print(i + 1, '|', f2(g))
    print('signings', sum(g['kind'] == 'signing' for g in G), 'extensions', sum(g['kind'] == 'extension' for g in G))


if __name__ == '__main__':
    main()
