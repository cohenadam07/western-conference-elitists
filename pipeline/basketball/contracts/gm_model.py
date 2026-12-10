"""gm_model.py — what the market would have paid for a contract, and the grade against it (NBA GM Savant 1.2.0).

    python3 gm_model.py           the chosen model (market_spec.json), every contract graded -> data/gm_feed/contract_grades.json,
                                  market_model.json (about a minute; the nightly update runs this)
    python3 gm_model.py select [power]  choose the model again (power: only the ridge and the power): inputs, power and ridge by out-of-sample error (about 15 minutes),
                                  and the calibration gate -> data/gm_feed/market_spec.json. By hand, when the rules change.

The contracts are gm_contracts.build's: every free-agent signing, re-signing and extension since 2005-06 with a date and a
known end. Each contract-season has the value GM Savant projected for it on the signing day, the player's age, and what was
known of him that day. The model predicts pay as a share of the season's cap:
  - two-sided Tobit: a maximum salary says the market would pay at least that (censored from above), a minimum that it would
    pay at most that (censored from below; Adam, Dec 1 2026). Until 1.1.0 minimum deals were left out of the fit, so the only
    low-value players it saw were those teams overpaid: every minimum deal read as a bargain and every max deal as a bust.
  - rookie-scale and two-way seasons stay out (the CBA sets those), and a draft pick's first deal (his draft grade has it);
  - extensions are in the fit: they are the market's price too, and most max deals are extensions;
  - pay is fitted on a power of its share of the cap (pay is skewed), chosen by out-of-sample error;
  - each signing summer has its own level and price, shrunk toward the pooled ones (ridge).
Out of sample, two ways, for every signing summer from 2008-09 (an input is kept only if it lowers the error both ways; the summers
before it are graded by the plain line: projected value, age, length):
  forecast    trained on earlier summers only: a summer's own market is unknown;
  grading     trained on earlier summers plus the other contracts of the same summer (five folds): never the contract itself,
              never anything later.
The grade, each season: (predicted pay, floored at his minimum salary and capped at his maximum, less his pay) / the summer's price
of a point, summed over the contract; "what the market would pay" is the same capped prediction. His maximum (round 3, Adam Dec 10
2026: market_cap) is the CBA's for his years of service as the contract starts, at the higher tier where his honours meet the
Higher Max Criteria (cba_max); until then the grade had no ceiling. The price of a point is the slope of
the plain market line (pay on projected value, age and length, two-sided) that summer: the model's own inputs overlap with the
projection (what he was paid before, his first season's projection), so its slope on the projection alone is not a price.

At the time uses the signing-day projection for every season of the contract, played or not. As it turned out uses what he
produced in seasons played; in the season in progress what he has produced plus the projection of the rest (as GM Savant's own
grades do); after it, today's projection. A contract still running is marked in progress.
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm_contracts as GC  # noqa: E402
import gm_market as M  # noqa: E402
import gm_path  # noqa: E402
from cba_engine import Engine, season_of  # noqa: E402

OUT = os.path.join(HERE, 'data', 'gm_feed')
SPEC = os.path.join(OUT, 'market_spec.json')
FIRST, TEST_FROM = '2005-06', '2008-09'
POS = ('Guard', 'Wing', 'Big')
GATE = 10.0                                  # points a season: the calibration gate (Adam, Dec 1 2026)
CBA = Engine()
HONOURS = os.path.join(HERE, 'data', 'honours.json')       # honours.py writes it from the Mac's awards.json (the cloud has no awards.json)


def _honours():
    """{NBA id: {season: {'all_nba', 'dpoy', 'mvp'}}}: the honours the CBA's higher maximum reads."""
    out = defaultdict(dict)
    for s, v in json.load(open(HONOURS))['seasons'].items():
        for pid, h in v.items():
            out[int(pid)][s] = set(h)
    return out


HON = _honours()


# ------------------------------------------------------------------ round 3 (Adam, Dec 10 2026): the switches, set from market_spec.json
# market_cap  'the CBA maximum at signing': what the market would pay a season may not exceed the CBA's maximum salary for his
#             years of service as the contract starts, at the higher tier where his honours meet the Higher Max Criteria (cba_max).
#             Before it, the grade had no ceiling ("the best players are worth more than the maximum", round 1).
# spread      'by projection': the simulated right model's spread grows with the projection (SPREAD, measured below); before it,
#             one spread a fitted model for every contract.
CAP_AT_MAX, SPREAD_BY_PROJECTION = False, False


def configure(spec):
    global CAP_AT_MAX, SPREAD_BY_PROJECTION
    CAP_AT_MAX = spec.get('market_cap') == 'the CBA maximum at signing'
    SPREAD_BY_PROJECTION = spec.get('spread') == 'by projection'


LAST_MAX = max(s for s, v in CBA.T.items() if ((v.get('max_salary') or {}).get('value')))


def cba_max(season, yos, higher):
    """The CBA's maximum salary in a season for a player with `yos` years of service as his contract starts (cba_engine.max_salary:
    the 25/30/35% tiers of cba_thresholds.json), at the agreement's higher tier for his band where `higher` (his honours meet the
    Higher Max Criteria, cba_engine.meets_higher_max): 5th_year_30pct below 7 years, designated_veteran_35pct for 7 to 9. The
    tier's other conditions (his own team; exactly a fifth-year or eighth/ninth-year player) are not checked: this is a ceiling.
    A season after the last on file: the same share of its projected cap as that season's."""
    s = min(season, LAST_MAX)
    ht = CBA.T[s]['max_salary'].get('higher_tiers') or {}
    t = None if not higher or yos >= 10 else '5th_year_30pct' if yos < 7 else 'designated_veteran_35pct'
    amt = CBA.max_salary(s, yos, higher_tier=t if t in ht else None).value
    if s != season:
        amt = amt / M.cap(s) * M.cap_or_projected(season)[0]
    return int(round(amt))


def honours_known(pid, date, end):
    """What was known of his honours on the signing day: the three seasons before the league year he signed in (the CBA's own
    reading), and never a season whose regular season had not ended by then (2019-20 ended in August 2020; `end` is
    gm_contracts' last regular-season day). -> (through, All-NBA or DPOY seasons of the three, MVP in one of them, meets the
    Higher Max Criteria)."""
    through = M.nxt(season_of(date), -1)
    if end(through) >= date:
        through = M.nxt(through, -1)
    hb = HON.get(pid, {})
    last3 = [M.nxt(through, -k) for k in range(3)]
    return (through, sum(bool({'all_nba', 'dpoy'} & hb.get(s, set())) for s in last3), any('mvp' in hb.get(s, set()) for s in last3),
            bool(CBA.meets_higher_max(hb, through).value))


# ------------------------------------------------------------------ the contracts, with what was known that day
def build():
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
        A = GC.build(T)
        gm = os.path.dirname(os.path.abspath(gm_path.out()))
        sys.path.insert(0, gm)
        sys.path.insert(0, os.path.dirname(gm))
        import grade as G
    B, SN = GC._B, G.SN
    now = f'{G.NOW_SEASON - 1}-{str(G.NOW_SEASON)[2:]}'
    by = defaultdict(list)
    for cs in A.values():
        for c in cs:
            if c['kind'] == 'signing':
                by[B.effective(c['date'])].append(c['date'])
    opens = {s: min([d for d, n in sorted(Counter(v).items()) if n >= 3] or v) for s, v in by.items()}      # the summer's first busy day
    out, left = [], Counter()
    for b, cs in A.items():
        for i, c in enumerate(cs):
            if c['kind'] not in ('signing', 'extension') or (c['date'] or '') < f'{FIRST[:4]}-07-01':
                continue
            if c['end_unknown'] or c['start_unknown']:
                left['its end or its start is not on file'] += 1
                continue
            try:
                sn = SN.project(G.pid_of('player:' + b), c['date'])
            except Exception:  # noqa: BLE001 - a player GM Savant's projection has no rows for
                sn = {}
            if not str(sn.get('basis', '')).startswith('projection') or sn.get('origin_season') is None:
                left['no projection on the signing day (no NBA season yet)'] += 1
                continue
            o = sn['origin_season']
            pr = {f'{o + k - 1}-{str(o + k)[2:]}': x for k, x in enumerate(sn['expected'], 1) if x is not None}
            bp = SN.BY.get(G.pid_of('player:' + b), {})
            ys = [y for y in bp if y <= o]
            if not ys or any(x['season'] not in pr for x in c['seasons']):
                left['no projection that far ahead'] += 1
                continue
            last, s0 = bp[max(ys)], c['start']
            yos = sum(1 for x in T.yos_seasons(b) if x < s0)
            before = [p for p in cs[:i] if p['date'] and p['date'] < c['date']]
            pp = before[-1] if before else None
            prev = None
            if pp:
                z = ([x for x in pp['seasons'] if x['season'] < s0] or pp['seasons'][:1])[-1]
                prev = z['pay'] / (M.cap_or_projected(z['season'])[0] or 1e12)
            ev = [e for e in B.events.get(b, []) if e['date'] < c['date']]
            signs = [e for e in ev if e['kind'] in ('sign', 're-sign', 'claim')]
            summer = B.effective(c['date'])
            frac, in_season = 1.0, c['kind'] == 'signing' and B.opener(s0) < c['date'] <= B.end(s0)
            if in_season:
                a, z, d = (dt.date.fromisoformat(x) for x in (B.opener(s0), B.end(s0), c['date']))
                frac = max(((z - d).days + 1) / ((z - a).days + 1), 0.02)
            rows = []
            vid, pid = G.vid_of('player:' + b), G.pid_of('player:' + b)
            hon = honours_known(pid, c['date'], B.end)
            today = None
            for k, x in enumerate(c['seasons']):
                s, y = x['season'], int(x['season'][:4]) + 1
                cp, st = M.cap_or_projected(s)
                f = frac if k == 0 else 1.0
                rm = (x['row'].get('detail') or {}).get('rule_match') or []
                lo, hi = M.min_for(s, yos + k), M.max_for(s, yos + k)
                full = x['pay'] / f
                if s < now:
                    v, how = G.VAL.get((vid, y), 0.0), 'played'
                    if f < 1:                      # signed during the season: his share with this team
                        v *= G.SHARE.get((vid, y), {}).get({'BKN': 'BRK', 'CHA': 'CHO', 'PHX': 'PHO'}.get(x['team'], x['team']), f)
                else:
                    if today is None:
                        today = G.pv_player_seasons(pid, G.TODAY)[0]
                    v = today.get(y, 0.0) + (G.VAL.get((vid, y), 0.0) if s == now else 0.0)
                    how = 'in progress' if s == now else 'not played yet'
                rows.append({'season': s, 'k': k + 1, 'pay': x['pay'], 'cap': cp, 'cap_status': st, 'share': full / cp, 'frac': f, 'proj': pr[s], 'realized': v, 'how': how,
                             'verified': x['row']['verification'] in M.VERIFIED and st == 'set', 'yos': yos + k, 'lo': lo, 'hi': hi, 'cba_max': cba_max(s, yos, hon[3]),
                             'option': x.get('option'), 'team': x['team'],
                             'minimum': any(m.startswith('minimum') for m in rm) or bool(lo and full <= lo * 1.02),
                             'rookie_scale': any(m.startswith('rookie scale') for m in rm)})
            # waived: at the time, the contract as signed (the waiver is hindsight). The seasons after it are rebuilt: their number
            # from the length signed, else from the dead money (a stretch spreads n seasons over 2n + 1, in equal parts); their pay
            # continues the last raise. As it turned out, they produce nothing and cost what the team still owed (Adam, Dec 1).
            dm = c.get('dead_money_after') if c.get('waived_on') else None
            n_after = 0
            if c.get('waived_on') and c['ended'] == 'waived':
                if c.get('signed_years') and c['signed_years'] > len(rows):
                    n_after = c['signed_years'] - len(rows)
                elif dm:
                    a_ = [x[1] for x in dm['by_season']]
                    m_ = len(a_)
                    n_after = (m_ - 1) // 2 if m_ >= 3 and m_ % 2 and max(a_) - min(a_) <= 0.01 * max(a_) else m_
            # never past the longest contract the CBA allowed for it (gm_contracts.max_term: Luol Deng's four equal payments are a
            # two-season remainder stretched, not four seasons)
            mt = GC.max_term({'start': s0, 'kind': 'signing' if c['kind'] == 'signing' else 'extension', 'ledger_kind': c['ledger_kind']})
            if mt:
                n_after = max(0, min(n_after, mt - len(rows)))
            if dm and not c.get('signed_years'):
                a_ = [x[1] for x in dm['by_season']]
                if len(a_) >= 3 and max(a_) - min(a_) <= 0.01 * max(a_) and len(rows) + len(a_) > (mt or 99):
                    n_after = max(0, min(n_after, (len(a_) - 1) // 2 or 1, (mt or 99) - len(rows)))
            lr = rows[-1]
            g_ = max(-0.08, min(0.08, rows[-1]['pay'] / rows[-2]['pay'] - 1)) if len(rows) >= 2 and rows[-2]['frac'] == 1 else 0.0
            for j in range(1, n_after + 1):
                s = M.nxt(lr['season'], j)
                if s not in pr:
                    break
                cp, st = M.cap_or_projected(s)
                pay = lr['pay'] / lr['frac'] * (1 + g_) ** j
                lo, hi = M.min_for(s, yos + len(rows)), M.max_for(s, yos + len(rows))
                rows.append({'season': s, 'k': len(rows) + 1, 'pay': int(round(pay)), 'cap': cp, 'cap_status': st, 'share': pay / cp, 'frac': 1.0, 'proj': pr[s], 'realized': 0.0,
                             'how': 'after the waiver', 'after_waiver': True, 'verified': False, 'yos': yos + len(rows), 'lo': lo, 'hi': hi, 'cba_max': cba_max(s, yos, hon[3]),
                             'option': None, 'team': lr['team'],
                             'minimum': bool(lo and pay <= lo * 1.02), 'rookie_scale': False})
            owed = sum(a / M.cap_or_projected(x)[0] for x, a in dm['by_season']) if dm else 0.0
            r0 = rows[0]
            mx = bool(r0['hi'] and r0['pay'] / r0['frac'] >= r0['hi'] - 1) or any(m.startswith('maximum') for m in (c['seasons'][0]['row'].get('detail') or {}).get('rule_match') or [])
            for r in rows:
                r['type'] = 'max' if mx else 'minimum' if r['minimum'] else 'negotiated'
            p = [max(r['proj'], 0) / 100 for r in rows]
            rk = bool(pp and pp['kind'] == 'rookie scale')
            # a young player's max or near-max deal, signed on his rookie deal or right after it (an extension, or his restricted
            # free agency): the projection underrates young stars, so these grade low (until the models revisit)
            near_max = bool(r0['hi'] and r0['pay'] / r0['frac'] >= 0.9 * r0['hi'])
            after_rookie = bool(rk and (c['kind'] == 'extension' or c['ledger_kind'] == 're-sign')
                                and c['date'] <= f"{int(pp['seasons'][-1]['season'][:4]) + 2}-06-30")
            out.append({'player': (T.HIST_BY.get(b) or [{'player': next((x['player'] for x in T.CUR['contracts'] if x.get('br_id') == b), b)}])[0]['player'],
                        'br_id': b, 'team': c['team'], 'date': c['date'], 'kind': c['kind'], 'summer': summer, 'start': s0, 'rows': rows, 'max_deal': mx,
                        'age': round(float(last['age'] + int(s0[:4]) + 1 - last['y']), 1), 'pos': last.get('pos'), 'length': int(c.get('signed_years') or len(rows)),
                        'young_max': bool(near_max and after_rookie), 'prev_first': bool(pp and all(p['kind'] in ('10-day', 'two-way') for p in cs[:i] if p is not pp)), 'resign': c['ledger_kind'] == 're-sign', 'yos': yos, 'prev': None if prev is None else min(prev, 0.36), 'prev_rookie': rk,
                        'prev_max': bool(prev and prev >= 0.93 * r0['hi'] / r0['cap']) if r0['hi'] else False,
                        'rfa': bool(c['kind'] == 'signing' and ((rk and len(pp['seasons']) >= 4) or (pp and yos <= 3 and c['ledger_kind'] == 're-sign'))),
                        'let_go': bool(pp and pp.get('waived_on') and pp['waived_on'] < c['date'] and int(c['date'][:4]) - int(pp['waived_on'][:4]) <= 1),
                        'two_way': bool(signs and signs[-1].get('contract') == 'two-way'), 'ten_day': bool(signs and signs[-1].get('contract') == '10-day'),
                        'claimed': bool(signs and signs[-1]['kind'] == 'claim'), 'undrafted': last.get('draft_pick') is None and min(bp) > 1981,
                        'in_season': in_season, 'p1': p[0], 'proj_mean': float(np.mean([r['proj'] for r in rows])),
                        'late': min(max((dt.date.fromisoformat(c['date']) - dt.date.fromisoformat(opens.get(summer, c['date']))).days, 0), 90) / 30 if c['kind'] == 'signing' else 0.0,
                        'signed_years': c.get('signed_years'), 'option_declined': c.get('option_declined'), 'ended': c.get('ended'), 'waived_on': c.get('waived_on'),
                        'dead_money_after': dm, 'owed_share': owed, 'running': rows[-1]['season'] >= now, 'total_reported': c.get('total_reported'),
                        'honours_through': hon[0], 'hon_n': hon[1], 'hon_mvp': hon[2], 'higher_max': hon[3]})
    return out, dict(left), now


def fit_rows(cs, kinds=('signing', 'extension')):
    return [(c, r) for c in cs if c['kind'] in kinds for r in c['rows'] if r['verified'] and not r['rookie_scale']]


# ------------------------------------------------------------------ the inputs (each kept only if it lowers the error both ways)
# What he was paid before is not an input (Adam, Dec 1 2026): a market grade must not depend on his last contract. It cut the
# out-of-sample error most of anything (5.05% to 4.11%), but it priced Jalen Brunson's 2022 deal off his second-round pay and
# made veterans who took the minimum after big contracts look like $50M bargains (LeBron James, Khris Middleton, 2026).
def _prev(c):
    q = c['prev'] or 0.0
    return [q, float(c['prev'] is None), q * q * 4, float(c['prev'] is not None and q < 0.022), float(c['prev_max']), q * c['p1'] * 4]


INPUTS = {
    'how he came in': lambda c: [float(c[k]) for k in ('two_way', 'undrafted', 'ten_day', 'claimed')],
    'waived or bought out since': lambda c: [float(c['let_go'])],
    'restricted free agent': lambda c: [float(c['rfa']), float(c['rfa']) * c['p1']],
    'years of service': lambda c: [min(c['yos'], 12) / 10, float(c['yos'] <= 3), float(c['prev_rookie']), float(c['prev_rookie']) * c['p1']],
    'the first season\'s projection': lambda c: [c['p1'], c['p1'] ** 2, c['length'] / 5 * c['p1']],
    'position': lambda c: [float(c['pos'] == 'Wing'), float(c['pos'] == 'Big')],
    'his own team': lambda c: [float(c['resign'])],
    'signed during the season': lambda c: [float(c['in_season']), float(c['in_season']) * c['p1']],
    'days into the summer': lambda c: [min(c['late'], 1.0), max(c['late'] - 1, 0.0), min(c['late'], 1.0) * c['p1']],
    'his contract before was his first': lambda c: [float(c['prev_first']), float(c['prev_first']) * c['p1']],
    'an extension': lambda c: [float(c['kind'] == 'extension'), float(c['kind'] == 'extension') * c['p1']],
    'age past 33 and one-year deals': lambda c: [max(c['age'] - 33, 0) / 4, float(c['length'] == 1), float(c['length'] == 1) * c['p1']],
    # Round 3 (Adam, Dec 10 2026): the honours the CBA's higher maximum reads, as known on the signing day (honours_known): All-NBA
    # or Defensive Player of the Year seasons of the last three, an MVP in them, and whether they meet the Higher Max Criteria.
    # A market fact about a star that the projection does not carry (round 2's side test: error 4.70% to 4.37%).
    'honours known that day': lambda c: [c['hon_n'] / 3, float(c['hon_mvp']), float(c['higher_max'])],
}
SQUARE = 'the squared projection'          # of the season itself, as are the two bends
BENDS = {'a bend at zero': lambda p: max(-p, 0.0), 'a bend at 110 points': lambda p: max(p - 1.1, 0.0)}


def design(pairs, inputs, summers):
    base, idx = [], {s: i for i, s in enumerate(summers)}
    E = np.zeros((len(pairs), 2 * len(summers)))
    cache = {}
    for j, (c, r) in enumerate(pairs):
        a, p = (c['age'] - 27) / 4, r['proj'] / 100
        if id(c) not in cache:
            cache[id(c)] = [x for n in inputs if n in INPUTS for x in INPUTS[n](c)]
        base.append([1.0, p, a, a * a, c['length'] / 5, r['k'] / 5] + ([max(p, 0) ** 2] if SQUARE in inputs else [])
                    + [f(p) for n, f in BENDS.items() if n in inputs] + cache[id(c)])
        if c['summer'] in idx:
            E[j, 2 * idx[c['summer']]], E[j, 2 * idx[c['summer']] + 1] = 1.0, p
    return np.array(base, float), E


class Tobit:
    """Pay share to a power on the inputs, plus each summer's own level and slope (ridge), normal errors; maximum deals
    censored from above, minimum deals from below (low=False leaves minimum deals out, as 1.1.0 did)."""
    def __init__(self, inputs=(), power=1.0, lam=30.0, low=True):
        self.inputs, self.power, self.lam, self.low = tuple(inputs), power, lam, low

    def up(self, share):
        return np.asarray(share) ** self.power * 0.3 ** (1 - self.power)

    def down(self, z):
        return np.maximum(np.asarray(z) / 0.3 ** (1 - self.power), 0) ** (1 / self.power) if self.power != 1 else np.asarray(z)

    def fit(self, pairs):
        from scipy.optimize import minimize
        from scipy.special import log_ndtr
        if not self.low:
            pairs = [p for p in pairs if p[1]['type'] != 'minimum']
        self.summers = sorted({c['summer'] for c, _ in pairs})
        B, E = design(pairs, self.inputs, self.summers)
        X = np.hstack([B, E])
        self.nb = B.shape[1]
        y = self.up([r['share'] for _, r in pairs])
        t = np.array([r['type'] for _, r in pairs])
        hi, lo = t == 'max', t == 'minimum'
        u = ~(hi | lo)
        pen = np.r_[np.zeros(self.nb), np.full(E.shape[1], self.lam)] + 1e-6
        b0 = np.linalg.solve(X.T @ X + np.diag(pen), X.T @ y)
        s0 = np.log(np.std(y - X @ b0) + 1e-6)

        def f(th):
            b, ls = th[:-1], th[-1]
            sg = np.exp(ls)
            z = (y - X @ b) / sg
            lh, ll = log_ndtr(-z[hi]), log_ndtr(z[lo])
            P = 0.5 * (pen * b * b).sum() / sg ** 2
            val = 0.5 * (z[u] ** 2).sum() + u.sum() * ls - lh.sum() - ll.sum() + P
            d = np.zeros(len(y))
            d[u] = z[u]
            d[hi] = np.exp(np.minimum(-0.5 * z[hi] ** 2 - 0.9189385 - lh, 50.0))
            d[lo] = -np.exp(np.minimum(-0.5 * z[lo] ** 2 - 0.9189385 - ll, 50.0))
            return val, np.r_[-(X.T @ d) / sg + pen * b / sg ** 2, u.sum() - (d * z).sum() - 2 * P]
        r = minimize(f, np.r_[b0, s0], jac=True, method='L-BFGS-B', options={'maxiter': 500})
        self.beta, self.sigma = r.x[:-1], float(np.exp(r.x[-1]))
        return self

    def latent(self, pairs):
        B, E = design(pairs, self.inputs, self.summers)
        return np.hstack([B, E]) @ self.beta

    def predict(self, pairs):
        return self.down(self.latent(pairs))


def price_of(rows, summer, lam):
    """The summer's price of a point (share of the cap): the plain two-sided line's slope, pooled through that summer plus the
    summer's own shrunken part."""
    m = Tobit((), 1.0, lam).fit([p for p in rows if p[0]['summer'] <= summer])
    p = m.beta[1]
    if summer in m.summers:
        p += m.beta[m.nb + 2 * m.summers.index(summer) + 1]
    return float(p) / 100


def folds(cs, summer):
    o = np.random.default_rng(int(summer[:4])).permutation(len(cs))
    return {id(c): int(k % 5) for k, c in zip(o, cs)}


def oos(cs, make, proto, train=('signing', 'extension'), first=TEST_FROM, every=False):
    """{(contract, k): (prediction, latent, sigma)} for each summer, trained the protocol's way. every: all seasons (the
    grades), else the verified ones (the scores)."""
    rows, out = fit_rows(cs, train), {}
    allr = [(c, r) for c in cs for r in c['rows']] if every else fit_rows(cs)
    for s in sorted({c['summer'] for c in cs if c['summer'] >= first}):
        earlier = [p for p in rows if p[0]['summer'] < s]
        same = [p for p in rows if p[0]['summer'] == s]
        te_c = list({id(c): c for c, _ in allr if c['summer'] == s}.values())
        F = folds(te_c, s)
        for f in range(5 if proto == 'grading' else 1):
            te = [p for p in allr if p[0]['summer'] == s and (proto != 'grading' or F[id(p[0])] == f)]
            tr = earlier + ([p for p in same if F.get(id(p[0])) != f] if proto == 'grading' else [])
            if not te or len(tr) < 50:
                continue
            m = make().fit(tr)
            L = m.latent(te)
            for (c, r), l, v in zip(te, L, m.down(L)):
                out[(id(c), r['k'])] = (float(v), float(l), m.sigma)
    return out


def top(r):
    """His maximum that season, a share of the cap: the CBA's for his years of service at signing (round 3, market_cap), else
    max_for by the season's own years of service (what "the market would pay" was capped at until round 3)."""
    return (r['cba_max'] if CAP_AT_MAX else (r['hi'] or 1e12)) / r['cap']


def clipped(v, r):
    lo, hi = (r['lo'] or 0) / r['cap'], top(r)
    return min(max(v, lo), max(hi, lo))


def score(cs, P, kinds=('signing', 'extension')):
    e = np.array([(clipped(P[(id(c), r['k'])][0], r) - clipped(r['share'], r), r['cap']) for c, r in fit_rows(cs, kinds) if (id(c), r['k']) in P])
    return {'rows': len(e), 'rmse_share': round(float(np.sqrt((e[:, 0] ** 2).mean())), 5), 'mae_share': round(float(np.abs(e[:, 0]).mean()), 5),
            'median_abs_dollars': int(np.median(np.abs(e[:, 0]) * e[:, 1])), 'bias_share': round(float(e[:, 0].mean()), 5)}


def by_era(cs, P):
    out = {}
    for a, b, lab in M.ERAS:
        sub = [c for c in cs if a <= c['summer'] <= b and c['summer'] >= TEST_FROM]
        if b >= TEST_FROM and fit_rows(sub):
            out[lab] = score(sub, P)['rmse_share']
    return out


# ------------------------------------------------------------------ the calibration gate
def season_grade(v, r, price):
    """(predicted pay floored at his minimum, less pay) in points at the summer's price; a season signed after opening night
    counts the part of it left. With market_cap, the prediction is capped at his maximum first (clipped)."""
    return ((clipped(v, r) if CAP_AT_MAX else max(v, (r['lo'] or 0) / r['cap'])) - r['share']) * r['frac'] / price


YOUNG = 'max, not a young max extension'


def _groups(r, c):
    out = [r['type']]
    if r['type'] == 'max' and not c['young_max']:
        out.append(YOUNG)
    return out


def calibration(cs, P, prices, kinds=('signing', 'extension')):
    """The average grade a season, out of sample, by deal type and by projection decile."""
    g = [(_groups(r, c), r['proj'], season_grade(P[(id(c), r['k'])][0], r, prices[c['summer']])) for c, r in fit_rows(cs, kinds) if (id(c), r['k']) in P]
    out = {'by_type': {t: {'seasons': len(v), 'mean': round(float(np.mean(v)), 1)} for t in ('minimum', 'negotiated', 'max', YOUNG)
                       for v in [[x[2] for x in g if t in x[0]]] if v}}
    p = np.array([x[1] for x in g])
    o = np.argsort(p, kind='stable')
    out['by_decile'] = [{'projected': [round(float(p[ix[0]]), 1), round(float(p[ix[-1]]), 1)], 'seasons': len(ix), 'mean': round(float(np.mean([g[i][2] for i in ix])), 1)} for ix in np.array_split(o, 10)]
    out['all'] = {'seasons': len(g), 'mean': round(float(np.mean([x[2] for x in g])), 1)}
    out['fails'] = [t for t, v in out['by_type'].items() if abs(v['mean']) > GATE] + [f'decile {i + 1}' for i, v in enumerate(out['by_decile']) if abs(v['mean']) > GATE]
    return out


def simulated(cs, P, prices, make, n=200, kinds=('signing', 'extension')):
    """What the same calibration table would show if the model were exactly right: each contract's pay drawn from the model
    itself (its prediction plus one normal draw a contract), censored at his minimum and maximum, graded the same way.
    Deal type is read off the pay, so a right model grades the low draws (minimum deals) above zero and the rest below."""
    rng, m = np.random.default_rng(5), make()
    items = [(c, r) + P[(id(c), r['k'])] for c, r in fit_rows(cs, kinds) if (id(c), r['k']) in P]
    if not items:
        return {}
    cid = {}
    ci = np.array([cid.setdefault(id(c), len(cid)) for c, *_ in items])
    v = np.array([x[2] for x in items]); l = np.array([x[3] for x in items]); sg = np.array([x[4] for x in items])
    cap = np.array([r['cap'] for _, r, *_ in items]); frac = np.array([r['frac'] for _, r, *_ in items])
    lo = np.array([(r['lo'] or 0) / r['cap'] for _, r, *_ in items]); hi = np.maximum(np.array([top(r) for _, r, *_ in items]), lo + 1e-9)
    price = np.array([prices[c['summer']] for c, *_ in items]); young = np.array([c['young_max'] for c, *_ in items])
    p = np.array([r['proj'] for _, r, *_ in items])
    if SPREAD_BY_PROJECTION:                     # the spread grows with the projection (SPREAD, measured from the residuals)
        sg = sg * spread(p)
    vg = np.clip(v, lo, hi) if CAP_AT_MAX else np.maximum(v, lo)       # graded the same way as the real contracts (season_grade)
    dec = np.empty(len(items), int)
    for i, ix in enumerate(np.array_split(np.argsort(p, kind='stable'), 10)):
        dec[ix] = i
    T, D, S = defaultdict(list), [[] for _ in range(10)], defaultdict(list)
    for _ in range(n):
        y = m.down(l + sg * rng.normal(size=len(cid))[ci])
        k = np.where(y <= lo, 0, np.where(y >= hi, 2, 1))
        g = (vg - np.clip(y, lo, hi)) * frac / price
        for t, mask in (('minimum', k == 0), ('negotiated', k == 1), ('max', k == 2), (YOUNG, (k == 2) & ~young)):
            if mask.any():
                T[t].append(g[mask].mean())
                S[t].append(mask.mean())
        for i in range(10):
            D[i].append(g[dec == i].mean())
        T['all'].append(g.mean())
    q = lambda v: {'mean': round(float(np.mean(v)), 1), 'range_90': [round(float(np.percentile(v, 5)), 1), round(float(np.percentile(v, 95)), 1)]}
    return {'by_type': {t: {**q(v), 'share_of_seasons': round(float(np.mean(S[t])), 3)} for t, v in T.items() if t != 'all'}, 'by_decile': [q(v) for v in D], 'all': q(T['all'])}


def measure_spread(cs, P, power):
    """The spread of pay around the model by projection decile, out of sample (grading protocol), for the simulated right model.
    Each verified season's residual on the fitted scale (pay share to the power, less the model's prediction) over the spread of
    the model that predicted it; in each decile a censored normal fitted by maximum likelihood (maximum deals censored from above,
    minimum deals from below, as the model is), with its own centre, so a decile the model misses on average does not read as a
    wider one. The ratios are scaled so the seasons' average variance is the model's own: the shape changes, not the level.
    -> {'level': the out-of-sample spread over the model's own, 'deciles': [{'projected': median, 'range', 'seasons', 'spread': ratio,
    'centre'}] in decile order}."""
    from scipy.optimize import minimize
    from scipy.special import log_ndtr
    up = Tobit((), power).up
    it = [(r, P[(id(c), r['k'])]) for c, r in fit_rows(cs) if (id(c), r['k']) in P]
    z = np.array([(float(up(r['share'])) - x[1]) / x[2] for r, x in it])
    t = np.array([r['type'] for r, _ in it]); p = np.array([r['proj'] for r, _ in it])
    out = []
    for ix in np.array_split(np.argsort(p, kind='stable'), 10):
        zz, tt = z[ix], t[ix]
        hi, lo = tt == 'max', tt == 'minimum'
        u = ~(hi | lo)

        def nll(th):
            mu, s = th[0], np.exp(th[1])
            e = (zz - mu) / s
            return -((-np.log(s) - 0.5 * e[u] ** 2).sum() + log_ndtr(-e[hi]).sum() + log_ndtr(e[lo]).sum())
        f = minimize(nll, [float(np.mean(zz[u])) if u.any() else 0.0, 0.0], method='Nelder-Mead', options={'xatol': 1e-5, 'fatol': 1e-6, 'maxiter': 4000})
        out.append({'projected': round(float(np.median(p[ix])), 1), 'range': [round(float(p[ix].min()), 1), round(float(p[ix].max()), 1)],
                    'seasons': len(ix), 'censored_max': int(hi.sum()), 'censored_min': int(lo.sum()), 'sd': float(np.exp(f.x[1])), 'centre': round(float(f.x[0]), 3)})
    w = np.array([d['seasons'] for d in out]); s = np.array([d['sd'] for d in out])
    norm = float(np.sqrt((w * s ** 2).sum() / w.sum()))
    for d in out:
        d['spread'] = round(d.pop('sd') / norm, 3)
    return {'level': round(norm, 3), 'deciles': out}


# SPREAD: the simulated right model's spread at each projection, a multiple of the fitted model's own (round 3, Adam Dec 10 2026).
# Measured, not tuned: measure_spread on the round-3 model before this change (the four inputs plus honours, market_cap on, power
# 0.85, ridge 100, grading protocol, 3,287 verified seasons, Dec 10 2026), one censored normal a projection decile with its own centre.
# Each pair is (the decile's median projection, its spread over the model's own); between medians it is read off the line between
# them, beyond the end medians it stays flat. Recorded with its centres and censoring in market_spec.json "spread_measured".
#   decile          1      2      3      4      5      6      7      8      9     10
#   projected   -13.2   -0.3    7.2   14.0   23.3   35.9   51.6   71.2  100.7  172.9
#   spread      0.935  0.767  0.817  0.904  0.830  0.861  0.906  1.021  1.097  1.600
#   centre     -0.064 -0.123 -0.165 -0.241 -0.119  0.000  0.144  0.151  0.247  0.745   (in the model's spreads: the model's miss)
#   censored at the minimum in decile 1: 159 of 329; at the maximum in decile 10: 163 of 328
# - The level is left at the model's own: the ratios are scaled so the seasons' average variance is the fitted model's. Out of sample
#   the residuals are 1.151 times as wide overall; that level is not used (it would widen every range about 15%; a question for Adam).
# - Measured on round 2's model (no honours, no cap) the shape is the same (0.939 0.724 0.787 0.882 0.807 0.839 0.883 1.030 1.168
#   1.625, level 1.139): it is the market's, not this round's inputs'.
# - It does not only widen: deciles 1 to 7 sit below the model's own spread, so their ranges narrow; 8 to 10 widen.
SPREAD = ((-13.2, 0.935), (-0.3, 0.767), (7.2, 0.817), (14.0, 0.904), (23.3, 0.830), (35.9, 0.861), (51.6, 0.906), (71.2, 1.021),
          (100.7, 1.097), (172.9, 1.600))


def spread(p):
    x, y = zip(*SPREAD)
    return np.interp(p, x, y)


AVERAGE = 5.0                                # the average season, points (Adam, Dec 1 2026)


def gate(cs, P, prices, make):
    """The calibration gate (Adam, Dec 1 2026, in place of the first one): for everything, for signings and for extensions, every
    group (deal type, projection decile) inside the 90% range a right model shows (simulated), and the average season within
    +-5 points. Max deals may miss only where the miss is young players' max extensions (a known exception: the projection
    underrates young stars; the models revisit fixes it), so a max group that misses passes if it does without them."""
    out = {'passed': True, 'fails': [], 'known_exception': [], 'sets': {}}
    for name, kinds in (('everything', ('signing', 'extension')), ('signings', ('signing',)), ('extensions', ('extension',))):
        cal, sim = calibration(cs, P, prices, kinds), simulated(cs, P, prices, make, kinds=kinds)
        rows = []
        for t, v in cal['by_type'].items():
            rng_ = (sim['by_type'].get(t) or {}).get('range_90')
            rows.append((t, v['mean'], rng_, v['seasons']))
        for i, (v, sv) in enumerate(zip(cal['by_decile'], sim['by_decile'])):
            rows.append((f'decile {i + 1} ({v["projected"][0]:.0f} to {v["projected"][1]:.0f} points)', v['mean'], sv['range_90'], v['seasons']))
        groups = []
        for t, mean, rng_, n in rows:
            ok = rng_ is not None and rng_[0] <= mean <= rng_[1]
            groups.append({'group': t, 'seasons': n, 'mean': mean, 'right_model_90': rng_, 'inside': ok})
        miss = {g['group'] for g in groups if not g['inside'] and g['right_model_90'] is not None}
        if 'max' in miss and YOUNG not in miss and YOUNG in {g['group'] for g in groups}:
            miss.discard('max')
            out['known_exception'].append(f'{name}: max deals (inside without young players\' max extensions)')
        if abs(cal['all']['mean']) > AVERAGE:
            miss.add('the average season')
        out['fails'] += [f'{name}: {x}' for x in sorted(miss)]
        out['sets'][name] = {'average_season': cal['all'], 'groups': groups}
    out['passed'] = not out['fails']
    return out


def bands(cs, P, prices, lo_s='2021-22', hi_s='2025-26'):
    """Real median pay against what the model says the market would pay, by projection band and deal type."""
    out = []
    for a, b in ((-1e9, 0), (0, 35), (35, 70), (70, 110), (110, 160), (160, 1e9)):
        for t in ('minimum', 'negotiated', 'max'):
            v = [(r['pay'] / r['frac'], clipped(P[(id(c), r['k'])][0], r) * r['cap'], season_grade(P[(id(c), r['k'])][0], r, prices[c['summer']])) for c in cs for r in c['rows']
                 if (id(c), r['k']) in P and lo_s <= r['season'] <= hi_s and a <= r['proj'] < b and r['type'] == t and not r['rookie_scale']]
            if len(v) >= 5:
                out.append({'projected': f"{'below 0' if a < -1e8 else f'{a:.0f} to {b:.0f}' if b < 1e8 else f'{a:.0f} and up'}", 'type': t, 'seasons': len(v),
                            'median_pay': int(np.median([x[0] for x in v])), 'model_median': int(np.median([x[1] for x in v])), 'mean_grade': round(float(np.mean([x[2] for x in v])), 1)})
    return out


# ------------------------------------------------------------------ comparable contracts
class Comps:
    K = 5

    def fit(self, pairs):
        self.pool = list({id(c): c for c, _ in pairs}.values())
        F = np.array([[c['proj_mean'], c['age'], c['length']] for c in self.pool])
        self.mu, self.sd = F.mean(0), F.std(0) + 1e-9
        self.F = (F - self.mu) / self.sd
        self.yr = np.array([int(c['summer'][:4]) for c in self.pool])
        return self

    def nearest(self, c):
        f = (np.array([c['proj_mean'], c['age'], c['length']]) - self.mu) / self.sd
        d = np.sqrt(((self.F - f) ** 2).sum(1)) + 0.15 * np.abs(self.yr - int(c['summer'][:4]))
        d[[p['br_id'] == c['br_id'] and p['date'] == c['date'] for p in self.pool]] = np.inf
        return [(self.pool[i], float(d[i])) for i in np.argsort(d)[:self.K] if np.isfinite(d[i])]


def comps_for(cs):
    rows, out = [p for p in fit_rows(cs, ('signing',)) if not p[0]['max_deal']], {}
    for s in sorted({c['summer'] for c in cs}):
        pool = [p for p in rows if p[0]['summer'] <= s]
        if len({id(c) for c, _ in pool}) < 20:
            continue
        cm = Comps().fit(pool)
        for c in cs:
            if c['summer'] == s:
                out[id(c)] = [{'player': p['player'], 'team': p['team'], 'signed': p['date'], 'age': p['age'], 'length': p['length'],
                               'projected_per_season': round(p['proj_mean'], 1), 'pay_per_season': int(np.mean([r['pay'] for r in p['rows']])), 'distance': round(d, 2)}
                              for p, d in cm.nearest(c)]
    return out


# ------------------------------------------------------------------ the grades
def grades(cs, P, prices, comps):
    out = []
    for c in cs:
        rows = []
        for r in c['rows']:
            v = P.get((id(c), r['k']))
            if v is None or c['summer'] not in prices or prices[c['summer']] <= 0:
                rows = []
                break
            price = prices[c['summer']]
            g = season_grade(v[0], r, price)
            pred = max(v[0] * r['cap'], r['lo'] or 0) * r['frac']
            ctx = clipped(v[0], r) * r['cap'] * r['frac']
            rows.append({'season': r['season'], 'team': r['team'], 'type': r['type'], 'pay': r['pay'], **({'after_waiver': True} if r.get('after_waiver') else {}), 'projected': round(r['proj'] * r['frac'], 1), 'value': round(r['realized'], 1), 'how': r['how'],
                         'predicted_pay': int(round(pred)), 'market_would_pay': int(round(ctx)), 'price_per_point': int(round(price * r['cap'])), 'grade': round(g, 1),
                         **({'cap': 'projected'} if r['cap_status'] == 'projected' else {}), **({'option': r['option']} if r['option'] else {})})
        if not rows:
            continue
        # as it turned out: what he produced against what he was paid; seasons after a waiver produce nothing and cost what the team
        # still owed in place of what the contract would have paid
        after = [r for r in c['rows'] if r.get('after_waiver')]
        owed_adj = (sum(r['share'] for r in after) - c['owed_share']) / prices[c['summer']]
        to = sum(x['grade'] + x['value'] - x['projected'] for x in rows) + owed_adj
        played = sum(x['pay'] for x in rows if not x.get('after_waiver'))
        owed = (c.get('dead_money_after') or {}).get('total') or 0
        out.append({'player': c['player'], 'br_id': c['br_id'], 'team': c['team'], 'signed': c['date'], 'kind': c['kind'], 'age': c['age'], 'pos': c['pos'], 'length': c['length'],
                    'max_deal': c['max_deal'], 'young_max_extension': c['young_max'], 'seasons': rows, 'last_season': rows[-1]['season'], 'in_progress': any(x['how'] in ('in progress', 'not played yet') for x in rows),
                    'cost': played + owed, 'paid_while_he_played': played, 'owed_after_waiver': owed or None,
                    'pay': sum(x['pay'] for x in rows), 'predicted_pay': sum(x['predicted_pay'] for x in rows), 'market_would_pay': sum(x['market_would_pay'] for x in rows),
                    'grade': round(sum(x['grade'] for x in rows), 1), 'grade_turned_out': round(to, 1), 'ended': c['ended'],
                    **{k: c[k] for k in ('signed_years', 'option_declined', 'waived_on', 'dead_money_after') if c.get(k)}, 'comps': comps.get(id(c), [])})
    return out


def evaluate(cs, spec, full=True):
    configure(spec)
    mk = lambda: Tobit(spec['inputs'], spec['power'], spec['ridge'])
    rows = fit_rows(cs)
    prices = {s: price_of(rows, s, spec['ridge']) for s in sorted({c['summer'] for c in cs}) if len([p for p in rows if p[0]['summer'] <= s]) >= 50}
    Pg = oos(cs, mk, 'grading')
    res = {'out_of_sample': {}, 'prices_2026_27_cap': {s: int(round(p * M.cap('2026-27'))) for s, p in prices.items()}}
    res['out_of_sample']['this model | grading'] = {**score(cs, Pg), 'by_era_rmse': by_era(cs, Pg), 'signings': score(cs, Pg, ('signing',)), 'extensions': score(cs, Pg, ('extension',))}
    res['calibration'] = calibration(cs, Pg, prices)
    res['calibration_signings'] = calibration(cs, Pg, prices, ('signing',))
    res['calibration_extensions'] = calibration(cs, Pg, prices, ('extension',))
    res['bands_2021_26'] = bands(cs, Pg, prices)
    res['gate'] = gate(cs, Pg, prices, mk)
    if full:
        Pf = oos(cs, mk, 'forecast')
        res['out_of_sample']['this model | forecast'] = {**score(cs, Pf), 'by_era_rmse': by_era(cs, Pf)}
        old = lambda: Tobit(('position',), 1.0, 30.0, low=False)
        for proto in ('grading', 'forecast'):
            P = oos(cs, old, proto, train=('signing',))
            res['out_of_sample'][f'1.1.0 model | {proto}'] = {**score(cs, P), 'by_era_rmse': by_era(cs, P)}
            if proto == 'grading':
                op = {s: 0 for s in prices}
                for s in op:
                    tr = [p for p in fit_rows(cs, ('signing',)) if p[0]['summer'] <= s]
                    m = old().fit(tr)
                    op[s] = (m.beta[1] + (m.beta[m.nb + 2 * m.summers.index(s) + 1] if s in m.summers else 0)) / 100
                res['calibration_1_1_0'] = calibration(cs, P, op)
                res['bands_1_1_0'] = bands(cs, P, op)
        res['simulated_if_right'] = simulated(cs, Pg, prices, mk)
    return res, prices


def select(cs, kept0=None, old=None):
    """Forward selection: at each step add the input that lowers the grading error most, if it lowers the forecast error too;
    then the ridge by the grading error, and the power by error and calibration."""
    train = {}
    for k in (('signing',), ('signing', 'extension')):
        P = [score(cs, oos(cs, lambda: Tobit((), 1.0), pr, train=k), ('signing',))['rmse_share'] for pr in ('grading', 'forecast')]
        train[' and '.join(k)] = P
    print('extensions in the fit, error on signings [grading, forecast]:', train)
    err = lambda inp, pw, lam: [score(cs, oos(cs, lambda: Tobit(inp, pw, lam), pr))['rmse_share'] for pr in ('grading', 'forecast')]
    power, lam, log = 1.0, 30.0, []
    for p in (1.0, 0.75, 0.6, 0.5):
        log.append(('power', p, err((), p, lam)))
        print(log[-1], flush=True)
    cur = min((x[2], x[1]) for x in log)
    power = cur[1]
    kept, best = (), err((), power, lam)
    tried = []
    if kept0 is not None:                        # `gm_model.py select power`: the inputs as chosen, the rest again
        kept, tried = tuple(kept0), (old or {}).get('tried', [])
    if kept0 is not None and 'backward' in sys.argv:
        # Round 2 (Adam, Dec 1 2026): the inputs kept before, less what he was paid before, each kept only if it still wins out of
        # sample both ways: dropping it must raise the error under both protocols
        kept = tuple(n for n in kept0 if n in INPUTS or n in BENDS or n == SQUARE)
        best = err(kept, power, lam)
        for n in list(kept):
            e = err(tuple(x for x in kept if x != n), power, lam)
            win = e[0] > best[0] + 1e-5 and e[1] > best[1] + 1e-5
            tried.append({'without': n, 'grading': e[0], 'forecast': e[1], 'with': best, 'kept': win})
            print('  without', n, e, 'with', best, 'kept' if win else 'dropped', flush=True)
            if not win:
                kept = tuple(x for x in kept if x != n)
                best = e
    while kept0 is None:
        res = []
        for n in list(INPUTS) + [SQUARE] + list(BENDS):
            if n in kept:
                continue
            e = err(kept + (n,), power, lam)
            res.append((e, n))
            tried.append({'with': list(kept), 'input': n, 'grading': e[0], 'forecast': e[1], 'before': best})
            print('  ', n, e, flush=True)
        ok = [x for x in res if x[0][0] < best[0] - 1e-5 and x[0][1] < best[1] - 1e-5]
        if not ok:
            break
        best, n = min(ok)
        kept += (n,)
        print('kept', n, best, flush=True)
    # the ridge, then the power: among those within 1% of the best error both ways, the one whose worst calibration group
    # (deal type or projection decile) misses zero by least
    rd = {l: err(kept, 1.0, l) for l in (10.0, 30.0, 100.0, 300.0)}
    lam = min(rd, key=lambda l: rd[l][0])
    pw = {p: err(kept, p, lam) for p in (1.0, 0.85, 0.75, 0.6, 0.5)}
    rows = fit_rows(cs)
    prices = {s: price_of(rows, s, lam) for s in sorted({c['summer'] for c in cs}) if len([p for p in rows if p[0]['summer'] <= s]) >= 50}
    near = [p for p in pw if all(pw[p][i] <= 1.01 * min(v[i] for v in pw.values()) for i in (0, 1))]
    miss = {}
    for p in near:
        k = calibration(cs, oos(cs, lambda: Tobit(kept, p, lam), 'grading'), prices)
        miss[p] = max(abs(v['mean']) for v in list(k['by_type'].values()) + k['by_decile'])
    power = min(miss, key=miss.get)
    print('power', pw, '| within 1%', miss, '->', power, '| ridge', rd, '->', lam)
    return {'inputs': list(kept), 'power': power, 'ridge': lam, 'tried': tried, 'power_oos': {str(k): v for k, v in pw.items()}, 'power_calibration_miss': {str(k): v for k, v in miss.items()}, 'ridge_oos': {str(k): v for k, v in rd.items()},
            'extensions_in_fit_error_on_signings': train}


def main():
    cs, left, now = build()
    print(f'contracts since {FIRST}: {len(cs)} ({sum(c["kind"] == "extension" for c in cs)} extensions), running {sum(c["running"] for c in cs)} | left out {left}'
          f' | fit rows {dict(Counter(r["type"] for _, r in fit_rows(cs)))}', flush=True)
    if 'select' in sys.argv:
        old = json.load(open(SPEC)) if 'power' in sys.argv or 'backward' in sys.argv else None
        if 'backward' in sys.argv:
            old = {**old, 'inputs': ['what he was paid before', 'waived or bought out since', 'days into the summer', 'years of service', 'a bend at zero']}
        # round 3's switches are rules, not choices: they carry over, and the search runs with them on
        keep = {k: v for k, v in json.load(open(SPEC)).items() if k in ('market_cap', 'spread')}
        configure(keep)
        spec = {**select(cs, old and old['inputs'], old), **keep}
        res, _ = evaluate(cs, spec)
        json.dump({'chosen_on': dt.date.today().isoformat(), **spec, **res}, open(SPEC, 'w'), indent=1)
        print(json.dumps({k: res[k] for k in ('out_of_sample', 'calibration', 'calibration_1_1_0', 'simulated_if_right')}, indent=1))
    spec = json.load(open(SPEC))
    res, prices = evaluate(cs, spec, full=False)
    mk = lambda: Tobit(spec['inputs'], spec['power'], spec['ridge'])
    # the first three summers have too few contracts before them for the kept inputs (Dwyane Wade's 2006 extension read $12M for
    # a maximum deal): the plain line (projected value, age, length), as 1.1.0 had; they are before the out-of-sample tests
    P = oos([c for c in cs if c['summer'] < TEST_FROM], lambda: Tobit((), 1.0, spec['ridge']), 'grading', first=FIRST, every=True)
    P.update(oos(cs, mk, 'grading', every=True))
    G = grades(cs, P, prices, comps_for(cs))
    os.makedirs(OUT, exist_ok=True)
    json.dump({'note': __doc__.split('    python3')[0].strip(), 'spec': {k: spec[k] for k in ('inputs', 'power', 'ridge', 'chosen_on', 'market_cap', 'spread') if k in spec}, 'as_of': now, 'left_out': left,
               'graded': len(G), **res},
              open(os.path.join(OUT, 'market_model.json'), 'w'), indent=1)
    json.dump({'model': 'two-sided Tobit', 'season': now, 'contracts': G}, open(os.path.join(OUT, 'contract_grades.json'), 'w'))
    print('graded', len(G), 'in progress', sum(g['in_progress'] for g in G), '| calibration', json.dumps(res['calibration']))
    gt = res['gate']
    print('GATE', 'passed' if gt['passed'] else 'FAILED: ' + '; '.join(gt['fails']), '| known exception:', '; '.join(gt['known_exception']) or 'none')
    GG = sorted(G, key=lambda g: g['grade'])
    f = lambda g: (f"{g['player']} | {g['team']} {g['signed'][:7]} {g['kind']} | {g['seasons'][0]['season']} to {g['last_season']} | {g['grade']:+.0f} | "
                   f"turned out {g['grade_turned_out']:+.0f}{' so far' if g['in_progress'] else ''} | pay ${g['pay'] / 1e6:.1f}M, market ${g['market_would_pay'] / 1e6:.1f}M{' | max' if g['max_deal'] else ''}")
    print('BEST\n ' + '\n '.join(f(g) for g in GG[::-1][:8]) + '\nWORST\n ' + '\n '.join(f(g) for g in GG[:8]))


if __name__ == '__main__':
    main()
