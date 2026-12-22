"""splits.py — the year-by-year split of a new deal: published, computed, or only estimated (B449).

When only a deal's total is reported, Basketball-Reference lists it with standard raises: 8% or 5% of the first salary a
year, adding up to the reported round number. Dec 22, 2026: 35 listed deals had that shape, and on 20 of them Fanspo
showed another split. Coby White's $74 million was listed as 22.8, 24.7 and 26.5; it is 26.8, 24.7 and 22.5.

  apply()      puts in the published salaries (data/reported_splits.json), and prices an extension signed at the maximum of
               a season whose cap is not set yet off the newest projection, then off the real cap once it is set
  later_seasons()  adds the seasons of a minimum deal the lists stop short of (Trevon Brazile's four-year deal had one)
  estimated()  finds the listed deals that still have the guessed shape and says so on every season of them, unless the
               outside check (outside_check.py) saw the same split elsewhere

An entry stops applying by itself once a list shows anything but the 'before' figures."""
import json
import os

import max_deals

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'data', 'reported_splits.json')
CHECK = os.path.join(HERE, 'data', 'outside_check.json')
ESTIMATE = "an estimate of the yearly split: only the total has been reported"
SHAPES = (0.08, 0.05, -0.05, -0.08)
SINCE_DAYS = 200                                         # a deal older than this has been filed and listed exactly


def load(path=FILE):
    return json.load(open(path))


def live(c, first=None):
    return sorted((s for s in c['seasons'] if s['cap_hit'] and not s['dead_money'] and not s['two_way'] and (not first or s['season'] >= first)),
                  key=lambda s: s['season'])


def newest_cap(season, th, projections):
    """(cap, 'set' or 'projected') for a season, or (None, None)."""
    v = (th.get(season, {}).get('salary_cap') or {}).get('value')
    if v:
        return v, 'set'
    p = projections.get(season)
    return (p['salary_cap'], 'projected') if p else (None, None)


def apply(contracts, th, data=None, projections=None):
    """Corrects the contracts in place. -> what changed."""
    data = data or load()
    projections = max_deals._load('cap_projections.json')['seasons'] if projections is None else projections
    done = []
    for d in data['deals']:
        for c in contracts:
            if c.get('br_id') != d['br_id']:             # he keeps the salary when he is traded, so the team is not tested
                continue
            rows = {s['season']: s['cap_hit'] for s in live(c) if s['season'] in d['before']}
            if not rows or any(v != d['before'][k] for k, v in rows.items()):
                continue
            how = {'to the dollar': 'published to the dollar', 'rounded as published': 'published, rounded to the nearest $100,000'}.get(d['precision'], d['precision'])
            max_deals._change(c, {k: d['salaries'][k] for k in rows}, 'reported', f"{d['fact']} ({how})", {'published_split': d['precision']}, sources=d['sources'])
            first = min(rows)
            rest = [s for s in live(c, first) if s['season'] not in rows] if d.get('rest_estimated') else []
            if rest:                                     # seasons of the same deal nobody has published: what is left of its total
                left, listed, new = d['total'] - sum(d['salaries'][k] for k in rows), sum(s['cap_hit'] for s in rest), {}
                for s in rest:
                    new[s['season']] = round(s['cap_hit'] * left / listed)
                new[rest[-1]['season']] += left - sum(new.values())
                max_deals._change(c, new, 'reported', ESTIMATE, {}, sources=d['sources'])
            for s in live(c, first) if d.get('estimate') else rest:
                s['figure_basis'], s['detail'] = ESTIMATE, {**(s['detail'] or {}), 'split_estimated': True}
            done.append({'player': c['player'], 'team': c['team'], 'season': first, 'was': rows[first], 'now': d['salaries'][first], 'why': 'published salary'})
    for d in data['projected_maximums']['deals']:
        cap, state = newest_cap(d['first'], th, projections)
        for c in contracts:
            if c.get('br_id') != d['br_id'] or not cap:
                continue
            rows = live(c, d['first'])
            if len(rows) != d['seasons']:
                continue                                  # another deal, or a season gone: nothing to price
            new = {s['season']: round(round(cap * d['share']) * (1 + d['raise'] * k)) for k, s in enumerate(rows)}
            if all(s['cap_hit'] == new[s['season']] for s in rows):
                continue
            was = rows[0]['cap_hit']
            pct = round(d['share'] * 100)
            max_deals._change(c, new, 'cba' if state == 'set' else 'reported',
                              f"a maximum extension: {pct}% of the {d['first']} cap" + (', set' if state == 'set' else f', projected at ${cap:,}; it moves when the league changes the projection or sets the cap'),
                              {'maximum_priced_on': {'cap': cap, 'state': state}}, sources=d['sources'])
            done.append({'player': c['player'], 'team': c['team'], 'season': d['first'], 'was': was, 'now': new[rows[0]['season']], 'why': f'maximum on the {state} cap'})
    return done


def later_seasons(contracts, data=None):
    """Adds the later seasons of a deal the lists stop short of. An entry applies only while his last listed season is the
    one it names. -> what was added."""
    done = []
    for d in (data or load())['later_seasons']:
        for c in contracts:
            rows = live(c)
            if c.get('br_id') != d['br_id'] or not rows or rows[-1]['season'] != d['listed_through']:
                continue
            for k, v in sorted(d['salaries'].items()):
                opt = d['options'].get(k)
                c['seasons'].append({'season': k, 'team': rows[-1]['team'], 'cap_hit': v, 'cash': None, 'option': opt, 'guarantee': d['guarantee'].get(k),
                                     'dead_money': False, 'two_way': False, 'verification': 'reported', 'marker': None,
                                     'sources': [{'source': x['source'], 'value': v, 'url': x['url']} for x in d['sources']],
                                     'detail': {'later_season': d['precision']}, 'as_of': rows[-1]['as_of'], 'figure_basis': d['fact'], 'tax_figure': v})
            done.append({'player': c['player'], 'team': c['team'], 'seasons': sorted(d['salaries'])})
    return done


def guessed(rows):
    """True when the seasons are one first salary and equal raises of exactly 5% or 8% of it, adding up to a round number."""
    a = [s['cap_hit'] for s in rows]
    if len(a) < 2 or any(x['source'] != 'Basketball-Reference' and x['value'] == s['cap_hit'] for s in rows for x in s['sources']):
        return False                                     # another source has the same figure
    r = next((r for r in SHAPES if all(abs(v - a[0] * (1 + r * k)) <= 2 for k, v in enumerate(a))), None)
    over = sum(a) % 500_000
    return r is not None and min(over, 500_000 - over) <= 2 * len(a)


def seen_elsewhere(path=CHECK):
    """Players whose split the outside check found the same on another site."""
    return set(json.load(open(path)).get('same_split', [])) if os.path.exists(path) else set()


def estimated(contracts, as_of, seen=None):
    """Labels the guessed splits in place. -> the players."""
    import datetime as dt
    seen = seen_elsewhere() if seen is None else seen
    since = (dt.date.fromisoformat(as_of) - dt.timedelta(days=SINCE_DAYS)).isoformat()
    out = []
    for c in contracts:
        if (c.get('date_signed') or '') < since or c.get('br_id') in seen:
            continue
        rows = live(c)
        for i in (0, 1):                                 # the new deal starts now, or next season after the old one
            if guessed(rows[i:]):
                for s in rows[i:]:
                    s['figure_basis'] = ESTIMATE
                    s['detail'] = {**(s['detail'] or {}), 'split_estimated': True}
                out.append(c['player'])
                break
    return sorted(out)
