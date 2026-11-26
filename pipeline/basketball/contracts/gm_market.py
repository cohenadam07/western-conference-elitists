"""gm_market.py — Module 6, Phase A: the market price of a Savant point, and the discount rate teams' contracts imply.

Light (seconds); reads NBA GM Savant's outputs read-only (GM_OUT, default the gm-savant worktree's out/):
  model_seasons.json   every player-season's Savant value (`valuer`: era-adjusted, what GM Savant grades with)
  snapshots.json       point-in-time projections for every ledger decision (five seasons of expected value)
and this pipeline's verified salaries (data/salaries_history.json). Writes data/gm_feed/market_price.json and
data/gm_feed/discount_study.json, and prints the summary for MODULE6_REPORT.md.

1. Market price (spec 6.1). Each season, over player-seasons whose salary is verified (two_source, rule_confirmed,
   hand_checked; every team row that season), the least-squares line
       salary as a share of that season's cap = floor + price x Savant value.
   price x cap is dollars per Savant point that season. Two pools:
     negotiated  rookie-scale and minimum seasons left out: the CBA sets those salaries, not the market;
     all         every verified player-season.
   Its interval: 400 bootstrap resamples of the player-seasons. Its error: the residual salary (dollars and share
   of cap), by CBA era.
2. Discount rate (spec 6.5), measured, not applied. Multi-year negotiated contracts (2 to 5 seasons, every season's
   salary verified and its cap set) signed with GM Savant's ledger date. What a team commits (each season's salary as
   a share of that season's cap, summed) against what it expected (GM Savant's projection that day, by season):
       committed = price x sum_k expected_k / (1 + r)^(k-1)
   r and price fit together by least squares; r's interval from 400 bootstrap resamples of the contracts.
   Compared with the 5% GM Savant uses (gm5.RATES). Nothing in GM Savant changes.

    python3 gm_market.py
"""
import json
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
OUT = os.path.join(DATA, 'gm_feed')
GM_OUT = os.environ.get('GM_OUT', os.path.join(HERE, '..', '..', '..', '..', 'gm-savant', 'pipeline', 'basketball', 'gm', 'out'))
if not os.path.isdir(GM_OUT):
    GM_OUT = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out'
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
VERIFIED = {'two_source', 'rule_confirmed', 'hand_checked'}
ERAS = [('1984-85', '1998-99', '1984-99'), ('1999-00', '2004-05', '1999-2005'), ('2005-06', '2010-11', '2005-11'),
        ('2011-12', '2016-17', '2011-17'), ('2017-18', '2022-23', '2017-23'), ('2023-24', '2025-26', '2023-26')]
LAST_DONE = '2025-26'
RNG = np.random.default_rng(7)
B = 400


def cap(s):
    return ((TH.get(s) or {}).get('salary_cap') or {}).get('value')


def era_of(s):
    return next((lab for a, b, lab in ERAS if a <= s <= b), None)


def nxt(s, k=1):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def rule_set(rows):
    rm = [m for r in rows for m in ((r.get('detail') or {}).get('rule_match') or [])]
    return any(m.startswith('rookie scale') or m.startswith('minimum') for m in rm)


def player_seasons(T):
    """{(nba_id, season): (salary, verified, rule_set)} from the salary history, every team row that season."""
    by = defaultdict(list)
    for r in T.HIST:
        if r['season'] > LAST_DONE or not r.get('nba_id'):
            continue
        det = r.get('detail') or {}
        if det.get('dead_money') or det.get('two_way') or det.get('br_lists_zero') or not r['cap_hit']:
            continue
        by[(r['nba_id'], r['season'])].append(r)
    rookie = set()
    for b in T.FIRST_PICK:
        hist = sorted({(r['season'], r['team']): r for r in T.HIST_BY.get(b, []) if r['cap_hit']
                       and not (r.get('detail') or {}).get('dead_money')}.values(), key=lambda r: r['season'])
        rk = T.rookie_deal(b, hist)
        if rk and 'seasons' in rk:
            nid = next((r.get('nba_id') for r in hist if r.get('nba_id')), None)
            rookie |= {(nid, s) for s, _, _ in rk['seasons']}
    out = {}
    for k, rows in by.items():
        out[k] = (sum(r['cap_hit'] for r in rows), all(r['verification'] in VERIFIED for r in rows),
                  rule_set(rows) or k in rookie)
    return out


def values():
    v = defaultdict(float)
    for r in json.load(open(os.path.join(GM_OUT, 'model_seasons.json'))):
        if r['season'] <= LAST_DONE and r.get('valuer') is not None:
            v[(r['id'], r['season'])] += r['valuer']
    return v


def ols(x, y):
    X = np.column_stack([np.ones_like(x), x])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta, y - X @ beta


def market(ps, val, pool):
    """Per season: floor, price (share of cap per point), dollars per point with its interval, residuals."""
    seasons = sorted({s for _, s in ps})
    out, resid = {}, defaultdict(list)
    for s in seasons:
        c = cap(s)
        if not c:
            continue
        pts = [(val[k], sal / c) for k, (sal, ver, rs) in ps.items() if k[1] == s and ver and k in val
               and (pool == 'all' or not rs)]
        if len(pts) < 25:
            out[s] = {'n': len(pts), 'note': 'fewer than 25 verified player-seasons: no fit'}
            continue
        x, y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
        (a, b), e = ols(x, y)
        boots = []
        for _ in range(B):
            i = RNG.integers(0, len(x), len(x))
            boots.append(ols(x[i], y[i])[0][1])
        lo, hi = np.percentile(boots, [2.5, 97.5])
        out[s] = {'n': len(pts), 'floor_share': round(float(a), 5), 'price_share_per_point': round(float(b), 7),
                  'dollars_per_point': int(round(b * c)), 'interval': [int(round(lo * c)), int(round(hi * c))],
                  'dollars_per_point_2026_27_cap': int(round(b * cap('2026-27'))),
                  'r2': round(float(1 - e.var() / y.var()), 3), 'rmse_share': round(float(np.sqrt((e ** 2).mean())), 4),
                  'rmse_dollars': int(round(np.sqrt((e ** 2).mean()) * c)), 'cap': c}
        resid[era_of(s)] += [(float(r), c) for r in e]
    eras = {}
    for a, b, lab in ERAS:
        rows = [v for s, v in out.items() if a <= s <= b and 'dollars_per_point' in v]
        r = resid.get(lab, [])
        if not rows:
            eras[lab] = {'seasons_fit': 0}
            continue
        eras[lab] = {'seasons_fit': len(rows), 'player_seasons': sum(v['n'] for v in rows),
                     'dollars_per_point_median': int(np.median([v['dollars_per_point'] for v in rows])),
                     'dollars_per_point_2026_27_cap_median': int(np.median([v['dollars_per_point_2026_27_cap'] for v in rows])),
                     'price_share_range': [min(v['price_share_per_point'] for v in rows), max(v['price_share_per_point'] for v in rows)],
                     'error_share_of_cap': round(float(np.sqrt(np.mean([e ** 2 for e, _ in r]))), 4),
                     'error_dollars_median_abs': int(np.median([abs(e) * c for e, c in r])),
                     'r2_median': round(float(np.median([v['r2'] for v in rows])), 3)}
    return out, eras


PRICED_FROM = '2005-06'          # cost-adjusted grades start here (Adam, Nov 25): 1999-2005's price (102 player-seasons,
#                                 $191,717 at today's cap) is out of line with every later era; earlier seasons are
#                                 "judged without salaries"
JUDGED_WITHOUT = 'judged without salaries'
SIGN_KINDS = ('free agent', 'multi-year', 'contract')


def max_amounts(s):
    c = cap(s)
    out = {int(round(c * q)) for q in (0.25, 0.30, 0.35)} if c else set()
    ms = ((TH.get(s) or {}).get('max_salary') or {}).get('value') or {}
    out |= {v for v in ms.values() if isinstance(v, (int, float))}
    return out


def signed_seasons(T):
    """Every negotiated signing on GM Savant's ledger with the seasons it owns (one team-season row goes to his last
    signing with that team that season), cut where the salary jumps more than 25% (an extension starting: the
    ledger has none). -> [{br_id, team, date, seasons: [row...], max_deal}]"""
    out = []
    for b, evs in T.LEDGER.items():
        signs = sorted((e for e in evs if e['kind'] in ('sign', 're-sign')), key=lambda e: e['date'])
        rows = {(r['season'], r['team']): r for r in T.HIST_BY.get(b, [])}
        for k, e in enumerate(signs):
            if e.get('contract') not in SIGN_KINDS:
                continue
            to = e['to'].replace('BRK', 'BKN').replace('CHO', 'CHA').replace('PHO', 'PHX')
            y = int(e['date'][:4]) if e['date'][5:7] >= '07' else int(e['date'][:4]) - 1
            s0 = f'{y}-{str(y + 1)[2:]}'
            later = [x['date'] for x in signs[k + 1:] if x['to'].replace('BRK', 'BKN').replace('CHO', 'CHA').replace('PHO', 'PHX') == to]
            nxt_sign = signs[k + 1]['date'] if k + 1 < len(signs) else '9999'
            seq, s = [], s0
            while (s, to) in rows and f'{s[:4]}-07-01' < nxt_sign and s <= LAST_DONE and len(seq) < 5:
                if any(d <= f'{int(s[:4]) + 1}-06-30' for d in later):
                    break
                r = rows[(s, to)]
                if seq and seq[-1]['cap_hit'] and r['cap_hit'] > 1.25 * seq[-1]['cap_hit']:
                    break
                seq.append(r)
                s = nxt(s)
            if seq:
                out.append({'br_id': b, 'team': to, 'date': e['date'], 'start': s0, 'seasons': seq,
                            'max_deal': bool(seq[0]['cap_hit']) and any(abs(seq[0]['cap_hit'] - m) <= 1000 for m in max_amounts(seq[0]['season']))})
    return out


def snapshot_index():
    by = defaultdict(list)
    for v in json.load(open(os.path.join(GM_OUT, 'snapshots.json'))):
        if v.get('expected') and v.get('origin_season') is not None and str(v.get('asset', '')).startswith('player:'):
            by[v['asset'][7:]].append(v)
    for v in by.values():
        v.sort(key=lambda x: x['as_of'])
    return by


_LAST_GAME = None


def origin_for(date):
    """The last regular season complete before a date, by its end year (as GM Savant's snapshots count it)."""
    global _LAST_GAME
    if _LAST_GAME is None:
        g = json.load(open(os.path.join(GM_OUT, 'games.json')))
        _LAST_GAME = sorted((max(d for v in t.values() for d in v), int(s[:4]) + 1) for s, t in g.items() if any(t.values()))
    done = [y for d, y in _LAST_GAME if d < date]
    return done[-1] if done else None


_PLAYED_END = None


def his_origin(br_id, date):
    """His last season played (by its end year) whose regular season ended before the date: what a projection made
    that day starts from (GM Savant's snapshots count origin_season this way)."""
    global _PLAYED_END
    if _PLAYED_END is None:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            import build_tab as T
        _PLAYED_END = T.PLAYED
    origin_for(date)
    ends = {int(s[:4]) + 1: d for d, s in ((d, f'{y - 1}-{str(y)[2:]}') for d, y in _LAST_GAME)}
    done = [int(s[:4]) + 1 for s, _ in _PLAYED_END.get(br_id, []) if ends.get(int(s[:4]) + 1, '9999') < date]
    return max(done) if done else None


_SNM, _PID = None, None


def live_projection(sg):
    """GM Savant's own point-in-time projection (snapshots.project: reads its stored models, writes nothing) for a
    signing with no stored snapshot, e.g. a re-signing with no other move since his last season."""
    global _SNM, _PID
    if _SNM is None:
        gm = os.path.dirname(GM_OUT)
        sys.path.insert(0, gm)
        sys.path.insert(0, os.path.dirname(gm))
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            import snapshots as _s
        _SNM = _s
        _PID = {}
        for v in json.load(open(os.path.join(GM_OUT, 'snapshots.json'))):
            if str(v.get('asset', '')).startswith('player:') and v.get('player') is not None:
                _PID.setdefault(v['asset'][7:], v['player'])
    pid = _PID.get(sg['br_id']) or next((r.get('nba_id') for r in sg['seasons'] if r.get('nba_id')), None)
    if pid is None:
        return None
    try:
        sn = _SNM.project(pid, sg['date'])
    except Exception:  # noqa: BLE001 - a player GM Savant's projection has no rows for
        return None
    return sn if str(sn.get('basis', '')).startswith('projection') and sn.get('origin_season') is not None else None


def projected_at_signing(sg, SN):
    """{season: projected value} from GM Savant's point-in-time projection for the signing day (snapshots.project,
    which agrees with the stored snapshots where both have the same information: 193 of 202 checked; the 9 others
    are mid-season signings, where the signing day knows more games). Else his latest stored snapshot
    before the signing date that projects from his own last season completed before that day, as one made that day
    (same information, nothing after the signing). GM Savant stores snapshots for signings, not re-signings, so a
    re-signing uses the one made at his last earlier move that summer or season. Seasons counted as GM Savant does:
    origin_season + k."""
    sn = live_projection(sg)              # GM Savant's projection made for the signing day itself
    if not sn:
        need = his_origin(sg['br_id'], sg['date'])
        cand = [v for v in SN.get(sg['br_id'], []) if v['as_of'] <= sg['date'] and v['origin_season'] == need]
        if not cand:
            return None
        sn = cand[-1]                     # else his stored one with the same information
    return {f'{sn["origin_season"] + k - 1}-{str(sn["origin_season"] + k)[2:]}': x
            for k, x in enumerate(sn['expected'], 1) if x is not None}


def market_expected(T, pool_max):
    """Refit (Adam, Nov 25): salary share = floor + price x the value projected for that season on the day he signed.
    pool_max: 'excluded' (max deals left out) or 'included'."""
    SN = snapshot_index()
    pts = defaultdict(list)
    n = {'signings': 0, 'with_projection': 0, 'max_deals': 0}
    for sg in signed_seasons(T):
        n['signings'] += 1
        if sg['max_deal']:
            n['max_deals'] += 1
            if pool_max == 'excluded':
                continue
        pr = projected_at_signing(sg, SN)
        if pr is None:
            continue
        n['with_projection'] += 1
        for r in sg['seasons']:
            s = r['season']
            det = r.get('detail') or {}
            if (s < PRICED_FROM or r['verification'] not in VERIFIED or det.get('dead_money') or det.get('two_way')
                    or rule_set([r]) or s not in pr or not cap(s)):
                continue
            pts[s].append((pr[s], r['cap_hit'] / cap(s)))
    out, resid = {}, defaultdict(list)
    for s in sorted(pts):
        if len(pts[s]) < 25:
            out[s] = {'n': len(pts[s]), 'note': 'fewer than 25: no fit'}
            continue
        x, y = np.array([p[0] for p in pts[s]]), np.array([p[1] for p in pts[s]])
        (a, b), e = ols(x, y)
        boots = []
        for _ in range(B):
            i = RNG.integers(0, len(x), len(x))
            boots.append(ols(x[i], y[i])[0][1])
        lo, hi = np.percentile(boots, [2.5, 97.5])
        c = cap(s)
        out[s] = {'n': len(x), 'floor_share': round(float(a), 5), 'price_share_per_point': round(float(b), 7),
                  'dollars_per_point': int(round(b * c)), 'interval': [int(round(lo * c)), int(round(hi * c))],
                  'dollars_per_point_2026_27_cap': int(round(b * cap('2026-27'))),
                  'r2': round(float(1 - e.var() / y.var()), 3), 'rmse_share': round(float(np.sqrt((e ** 2).mean())), 4)}
        resid[era_of(s)] += [(float(r), c) for r in e]
    eras = {}
    for a, b, lab in ERAS:
        rows = [v for s, v in out.items() if a <= s <= b and 'dollars_per_point' in v]
        r = resid.get(lab, [])
        pool = [p for s in pts if a <= s <= b for p in pts[s]]
        pooled = None
        if len(pool) >= 25:
            x, y = np.array([p[0] for p in pool]), np.array([p[1] for p in pool])
            (fa, fb), fe = ols(x, y)
            bb = [ols(x[i], y[i])[0][1] for i in (RNG.integers(0, len(x), len(x)) for _ in range(B))]
            lo, hi = np.percentile(bb, [2.5, 97.5])
            c27 = cap('2026-27')
            pooled = {'player_seasons': len(pool), 'seasons': sorted(s for s in pts if a <= s <= b),
                      'price_share_per_point': round(float(fb), 7), 'floor_share': round(float(fa), 5),
                      'dollars_per_point_2026_27_cap': int(round(fb * c27)), 'interval_2026_27_cap': [int(round(lo * c27)), int(round(hi * c27))],
                      'r2': round(float(1 - fe.var() / y.var()), 3), 'error_share_of_cap': round(float(np.sqrt((fe ** 2).mean())), 4)}
        if not rows:
            eras[lab] = {'seasons_fit': 0, 'pooled': pooled, 'note': JUDGED_WITHOUT if b < PRICED_FROM else 'too few'}
            continue
        w = [(v['interval'][1] - v['interval'][0]) / 2 / abs(v['dollars_per_point']) for v in rows if v['dollars_per_point']]
        eras[lab] = {'seasons_fit': len(rows), 'player_seasons': sum(v['n'] for v in rows),
                     'dollars_per_point_2026_27_cap_median': int(np.median([v['dollars_per_point_2026_27_cap'] for v in rows])),
                     'interval_pct_median': round(float(np.median(w)) * 100) if w else None,
                     'error_share_of_cap': round(float(np.sqrt(np.mean([e ** 2 for e, _ in r]))), 4),
                     'error_dollars_median_abs': int(np.median([abs(e) * c for e, c in r])),
                     'r2_median': round(float(np.median([v['r2'] for v in rows])), 3), 'pooled': pooled}
    return out, eras, n


def price_table(eras):
    """{season: price} for Phase B (salary_slots.py): each season from 2005-06 at its era's pooled price (max deals
    left out); earlier seasons judged without salaries. Seasons after 2025-26 take the latest era's price."""
    out = {}
    for a, b, lab in ERAS:
        pooled = (eras.get(lab) or {}).get('pooled')
        for y in range(int(a[:4]), int(b[:4]) + 1):
            s = f'{y}-{str(y + 1)[2:]}'
            if s < PRICED_FROM or not pooled:
                out[s] = {'priced': False, 'note': JUDGED_WITHOUT}
            else:
                out[s] = {'priced': True, 'era': lab, 'floor_share': pooled['floor_share'],
                          'price_share_per_point': pooled['price_share_per_point'], 'cap': cap(s)}
    return out


def max_for(season, yos):
    m = ((TH.get(season) or {}).get('max_salary') or {}).get('value') or {}
    return m.get('0-6' if yos <= 6 else '7-9' if yos <= 9 else '10+')


def min_for(season, yos):
    m = ((TH.get(season) or {}).get('minimum_scale') or {}).get('yos') or {}
    return m.get(str(min(yos, 10)))


def expected_cost(table, season, projected, yos):
    """What the market expected to pay for a season, in dollars (Adam, Nov 25): the market line on the value projected
    at signing, capped at that season's maximum salary for his years of service (a max deal for a player projected
    above the max grades as surplus, not as fair; the same cap applies to any deal near the max), and no lower than
    his minimum salary. None for a season judged without salaries, or with no cap set."""
    p = table.get(season)
    if not p or not p.get('priced') or not p.get('cap'):
        return None
    v = p['cap'] * (p['floor_share'] + p['price_share_per_point'] * projected)
    hi, lo = max_for(season, yos), min_for(season, yos)
    if hi:
        v = min(v, hi)
    if lo:
        v = max(v, lo)
    return int(round(v))


def origin_prices(T):
    """The market price for pay ÷ price: the era's average, total pay ÷ total projected value (as shares of each
    season's cap), on the same deals as the line (verified, negotiated, max deals left out, from 2005-06). The line's
    slope would charge every contract its floor (about 8-9% of the cap) in points it never bought, and a fit through
    the origin still grades the average deal below zero; the average makes a grade "better or worse than the
    average deal of his era"."""
    SN = snapshot_index()
    pts = defaultdict(list)
    for sg in signed_seasons(T):
        if sg['max_deal']:
            continue
        pr = projected_at_signing(sg, SN)
        if pr is None:
            continue
        for r in sg['seasons']:
            s = r['season']
            det = r.get('detail') or {}
            if (s < PRICED_FROM or r['verification'] not in VERIFIED or det.get('dead_money') or det.get('two_way')
                    or rule_set([r]) or s not in pr or not cap(s)):
                continue
            pts[era_of(s)].append((pr[s], r['cap_hit'] / cap(s)))
    out = {}
    for lab, p in pts.items():
        x, y = np.array([a for a, _ in p]), np.array([b for _, b in p])
        out[lab] = float(y.sum() / x.sum())       # the era's average: total pay ÷ total projected value (share of cap)
    return out


def grade_contracts(T, table, origin):
    """Cost-adjusted grade (Adam, Nov 25): for each season of a signing from 2005-06, the value projected at signing
    minus the Savant points his pay buys at the market price (pay ÷ price, uncapped), summed over the contract.
    Beside it, context only: the capped expected cost ("what the market would pay")."""
    SN = snapshot_index()
    name = {r['br_id']: r['player'] for r in T.HIST}
    out = []
    for sg in signed_seasons(T):
        if sg['date'] < f'{PRICED_FROM[:4]}-07-01':
            continue                     # a decision before 2005-06: judged without salaries, whatever it ran into
        pr = projected_at_signing(sg, SN)
        if pr is None:
            continue
        rows = []
        for r in sg['seasons']:
            s = r['season']
            p = table.get(s) or {}
            if not p.get('priced') or s not in pr or not r['cap_hit'] or (r.get('detail') or {}).get('dead_money'):
                continue
            yos = sum(1 for x in T.yos_seasons(sg['br_id']) if x < s)
            price_d = origin[era_of(s)] * cap(s)                 # dollars per point that season
            bought = r['cap_hit'] / price_d
            slope_bought = r['cap_hit'] / (p['price_share_per_point'] * cap(s))
            rows.append({'season': s, 'pay': r['cap_hit'], 'projected': round(pr[s], 1), 'points_bought': round(bought, 1),
                         'grade': round(pr[s] - bought, 1), 'grade_slope_price': round(pr[s] - slope_bought, 1),
                         'market_would_pay': expected_cost(table, s, pr[s], yos), 'tag': r['verification']})
        if rows:
            out.append({'player': name.get(sg['br_id'], sg['br_id']), 'br_id': sg['br_id'], 'team': sg['team'], 'signed': sg['date'],
                        'max_deal': sg['max_deal'], 'seasons': rows, 'pay': sum(x['pay'] for x in rows),
                        'grade': round(sum(x['grade'] for x in rows), 1),
                        'grade_slope_price': round(sum(x['grade_slope_price'] for x in rows), 1),
                        'market_would_pay': sum(x['market_would_pay'] or 0 for x in rows)})
    return out


def contracts(T):
    """Multi-year negotiated contracts with every season's salary verified and its cap set, and the ledger's date."""
    out = []
    for b, evs in T.LEDGER.items():
        signs = sorted((e for e in evs if e['kind'] in ('sign', 're-sign') and e.get('contract') in ('free agent', 'multi-year', 'contract')),
                       key=lambda e: e['date'])
        rows = {(r['season'], r['team']): r for r in T.HIST_BY.get(b, [])}
        for k, e in enumerate(signs):
            to = e['to'].replace('BRK', 'BKN').replace('CHO', 'CHA').replace('PHO', 'PHX')
            y = int(e['date'][:4]) if e['date'][5:7] >= '07' else int(e['date'][:4]) - 1
            s0 = f'{y}-{str(y + 1)[2:]}'
            nxt_sign = signs[k + 1]['date'] if k + 1 < len(signs) else '9999'
            seq, s = [], s0
            while (s, to) in rows and f'{s[:4]}-07-01' < nxt_sign and len(seq) < 6:
                seq.append(rows[(s, to)])
                s = nxt(s)
            if not 2 <= len(seq) <= 5 or seq[-1]['season'] > LAST_DONE:
                continue
            if any(r['verification'] not in VERIFIED or not cap(r['season']) or (r.get('detail') or {}).get('dead_money')
                   or rule_set([r]) for r in seq):
                continue
            out.append({'br_id': b, 'team': to, 'date': e['date'], 'start': s0,
                        'shares': [r['cap_hit'] / cap(r['season']) for r in seq], 'nba_id': seq[0].get('nba_id')})
    return out


def projections(cs):
    """Each contract's projected value by season from GM Savant's snapshot made for that signing (the projection with
    only what was known that day): matched by asset (player:<br_id>) and date, else his latest snapshot in the 30
    days before. Seasons counted as GM Savant does (grade.pv_player_seasons): origin_season + k, k = 1, 2..."""
    by = defaultdict(list)
    for v in json.load(open(os.path.join(GM_OUT, 'snapshots.json'))):
        if v.get('expected') and v.get('origin_season') is not None and str(v.get('asset', '')).startswith('player:'):
            by[v['asset'][7:]].append(v)
    for v in by.values():
        v.sort(key=lambda x: x['as_of'])
    import datetime as dt
    got = []
    for c in cs:
        cand = [v for v in by.get(c['br_id'], []) if v['as_of'] <= c['date']
                and (dt.date.fromisoformat(c['date']) - dt.date.fromisoformat(v['as_of'])).days <= 30]
        if not cand:
            continue
        sn = cand[-1]
        exp = {sn['origin_season'] + k: x for k, x in enumerate(sn['expected'], 1) if x is not None}
        y0 = int(c['start'][:4]) + 1                         # the contract's first season, by its end year
        ev = [exp.get(y0 + k) for k in range(len(c['shares']))]
        if any(x is None for x in ev):
            continue
        got.append({**c, 'expected': ev, 'snapshot': sn['as_of'], 'snapshot_event': sn.get('event')})
    return got


def fit_r(cs):
    """Least squares over r on a grid (price solved exactly for each r): committed = price x discounted expected."""
    T = np.array([sum(c['shares']) for c in cs])
    grid = np.round(np.arange(-0.10, 0.401, 0.0025), 4)

    def best(idx):
        sse = []
        for r in grid:
            D = np.array([sum(e / (1 + r) ** k for k, e in enumerate(cs[i]['expected'])) for i in idx])
            p = float(D @ T[idx] / (D @ D))
            sse.append(((T[idx] - p * D) ** 2).sum())
        j = int(np.argmin(sse))
        return float(grid[j]), sse
    idx = np.arange(len(cs))
    r, sse = best(idx)
    boots = [best(RNG.integers(0, len(cs), len(cs)))[0] for _ in range(B)]
    sse5 = sse[int(np.argmin(abs(grid - 0.05)))]
    return {'r': r, 'interval': [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
            'contracts': len(cs), 'sse_ratio_at_5pct': round(float(sse5 / min(sse)), 4)}


def main():
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    os.makedirs(OUT, exist_ok=True)
    ps, val = player_seasons(T), values()
    res = {}
    for pool in ('negotiated', 'all'):
        by_season, eras = market(ps, val, pool)
        res[pool] = {'by_season': by_season, 'by_era': eras}
    # sensitivity: one-source (reported) salaries too, before 2000 where verified ones are few
    ps_rep = {k: (s, True, rs) for k, (s, v, rs) in ps.items()}
    res['negotiated_incl_one_source'] = {'by_era': market(ps_rep, val, 'negotiated')[1]}
    json.dump({'note': __doc__.split('1. Market price')[1].split('2. Discount rate')[0].strip(), **res},
              open(os.path.join(OUT, 'market_price.json'), 'w'), indent=1)
    print('MARKET PRICE (negotiated): era, seasons fit, player-seasons, $/point (median, season $), $/point at the 2026-27 cap, error')
    for lab, e in res['negotiated']['by_era'].items():
        print(' ', lab, e)
    print('  one-source included:', {k: (v.get('player_seasons'), v.get('dollars_per_point_2026_27_cap_median')) for k, v in res['negotiated_incl_one_source']['by_era'].items()})
    print('MARKET PRICE (all deals):', {k: (v.get('player_seasons'), v.get('dollars_per_point_2026_27_cap_median'), v.get('error_share_of_cap')) for k, v in res['all']['by_era'].items()})
    refit = {}
    for pm in ('excluded', 'included'):
        bs, er, n = market_expected(T, pm)
        refit[f'max_{pm}'] = {'by_season': bs, 'by_era': er, 'counts': n}
    table = price_table(refit['max_excluded']['by_era'])
    json.dump({'note': market_expected.__doc__.strip(), 'priced_from': PRICED_FROM, 'before': JUDGED_WITHOUT,
               'expected_cost_rule': expected_cost.__doc__.strip(), 'price_by_season': table,
               'realized_value_fit': res, **refit},
              open(os.path.join(OUT, 'market_price.json'), 'w'), indent=1)
    print('REFIT on projected value at signing, max deals excluded:', refit['max_excluded']['counts'])
    for lab, e in refit['max_excluded']['by_era'].items():
        print(' ', lab, e)
    print('  max deals included:', {k: (v.get('player_seasons'), v.get('dollars_per_point_2026_27_cap_median'), v.get('r2_median')) for k, v in refit['max_included']['by_era'].items()})
    if os.environ.get('GM_DISCOUNT') != '1':
        return                                     # the discount rate stays 5% (Adam, Nov 25): the study is kept, not rerun
    cs = contracts(T)
    pc = projections(cs)
    print('contracts: multi-year negotiated, verified', len(cs), '| with a projection on the signing date', len(pc))
    disc = {'all': fit_r(pc) if len(pc) >= 30 else None}
    for a, b, lab in ERAS:
        sub = [c for c in pc if a <= c['start'] <= b]
        disc[lab] = fit_r(sub) if len(sub) >= 30 else {'contracts': len(sub), 'note': 'fewer than 30 contracts'}
    json.dump({'note': __doc__.split('2. Discount rate')[1].split('python3')[0].strip(), 'gm_savant_rate': 0.05, **disc},
              open(os.path.join(OUT, 'discount_study.json'), 'w'), indent=1)
    print('DISCOUNT RATE:', json.dumps(disc))


if __name__ == '__main__':
    main()
