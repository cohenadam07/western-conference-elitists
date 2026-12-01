"""gm_market.py — the pieces the market model (gm_model.py) and its checks share: caps, eras, maximums and minimums, and
which salaries count as verified.

Until 1.1.0 this file also decided which seasons a signing owned (signed_seasons, follow) and fit a price line on them.
Both are gone: gm_contracts.build is the one place that decides a contract's seasons, and gm_model.py is the price.
data/gm_feed/market_price.json and discount_study.json are the studies that file wrote in November 2026, kept for the
record and not rerun (the discount rate stays 5%: Adam, Nov 25).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
PROJ = json.load(open(os.path.join(HERE, 'data', 'cap_projections.json')))['seasons']
VERIFIED = {'two_source', 'rule_confirmed', 'hand_checked'}
ERAS = [('1984-85', '1998-99', '1984-99'), ('1999-00', '2004-05', '1999-2005'), ('2005-06', '2010-11', '2005-11'),
        ('2011-12', '2016-17', '2011-17'), ('2017-18', '2022-23', '2017-23'), ('2023-24', '2026-27', '2023-27')]
PRICED_FROM = '2005-06'          # cost grades start here (Adam, Nov 25): earlier seasons are "judged without salaries"


def nxt(s, k=1):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def cap(s):
    return ((TH.get(s) or {}).get('salary_cap') or {}).get('value')


LAST_SET = max(s for s in TH if cap(s))


def cap_or_projected(s):
    """(the season's cap, 'set' or 'projected'): the Contract tab's projection where the league has reported one
    (cap_projections.json); after that, the growth of the last projected season carried on, never above the 10% a year the
    CBA allows (cap_growth_limit)."""
    if cap(s):
        return cap(s), 'set'
    if s in PROJ:
        return PROJ[s]['salary_cap'], 'projected'
    last = max(PROJ) if PROJ else LAST_SET
    if s < last:
        return None, None
    base = PROJ[last]['salary_cap'] if PROJ else cap(last)
    before = cap_or_projected(nxt(last, -1))[0]
    g = min(base / before, 1.10)
    return int(round(base * g ** (int(s[:4]) - int(last[:4])))), 'projected'


def era_of(s):
    return next((lab for a, b, lab in ERAS if a <= s <= b), None)


def max_for(season, yos):
    """The maximum salary that season for his years of service; for a season whose cap is not set, its share of the cap."""
    m = ((TH.get(season) or {}).get('max_salary') or {}).get('value') or {}
    k = '0-6' if yos <= 6 else '7-9' if yos <= 9 else '10+'
    if m:
        return m.get(k)
    c = cap_or_projected(season)[0]
    return c and int(c * {'0-6': .25, '7-9': .30, '10+': .35}[k])


def min_for(season, yos):
    m = ((TH.get(season) or {}).get('minimum_scale') or {}).get('yos') or {}
    if m:
        return m.get(str(min(yos, 10)))
    c, st = cap_or_projected(season)
    if st != 'projected':
        return None
    m = TH[LAST_SET]['minimum_scale']['yos'].get(str(min(yos, 10)))
    return m and int(round(m * c / cap(LAST_SET)))
