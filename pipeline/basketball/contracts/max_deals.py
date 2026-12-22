"""max_deals.py — maximum deals signed before the season's cap was set, and trade bonuses the sources leave out (B428).

An extension at the maximum is signed for "25% of the cap" of a season whose cap is not known yet, and the lists price it
off the league's projection of the day. When the real cap is set they can go on showing the projection: Dec 22, 2026,
Basketball-Reference and ESPN still had De'Aaron Fox at $49,800,000, 30% of a projected $166.0M cap, where 30% of the real
$164,961,000 is $49,488,300. The rule rebuilds such a deal from the real cap: its first season is 25, 30 or 35% of a cap
the league once projected (data/cap_projections.json, "superseded") to the dollar, it was signed before the cap was set,
and every later season on it rises by 8% or 5% of the first. The first season becomes the same share of the real cap, or
105% of his last salary where that is more (Art. II s.7(a)); the later ones rise by the same percent.

Trade bonuses (data/trade_bonuses.json) are reported ones the lists leave out. Both stop applying by themselves once a
source shows the right figure."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SHARES = (0.25, 0.30, 0.35)
RAISES = (0.08, 0.05)


def _load(name):
    return json.load(open(os.path.join(HERE, 'data', name)))


def superseded():
    """{season: {'caps': [...], 'set': date the real cap was set}}"""
    return _load('cap_projections.json').get('superseded', {})


def bonuses():
    f = os.path.join(HERE, 'data', 'trade_bonuses.json')
    return _load('trade_bonuses.json')['deals'] if os.path.exists(f) else []


def last_salaries():
    """{(br_id, season): his biggest salary that season}, for the 105% rule."""
    out = {}
    for r in _load('salaries_history.json')['rows']:
        k = (r['br_id'], r['season'])
        out[k] = max(out.get(k, 0), r['cap_hit'] or 0)
    return out


def rebuilt(seasons, caps, cap, before):
    """seasons: [(season, salary)] from the deal's first season on. -> ([new salaries], share, raise, basis) or None."""
    first = seasons[0][1]
    share = next((q for q in SHARES for c in caps if first == round(c * q)), None)
    if not share or len(seasons) < 2:                    # one season alone could be a coincidence
        return None
    up = next((r for r in RAISES if all(abs(v - first * (1 + r * k)) <= 1 for k, (_, v) in enumerate(seasons))), None)
    if up is None:
        return None
    new, basis = round(cap * share), f'maximum {int(share * 100)}% of the {seasons[0][0]} cap'
    if before and round(before * 1.05) > new:
        new, basis = round(before * 1.05), f'maximum: 105% of his last salary, more than {int(share * 100)}% of the {seasons[0][0]} cap'
    return [round(new * (1 + up * k)) for k in range(len(seasons))], share, up, basis


def _change(c, news, tag, basis, rules, detail, sources=()):
    """Puts {season: salary} on a contract, and moves what is guaranteed with it when it was the sum of these seasons."""
    rows = [s for s in c['seasons'] if s['season'] in news]
    old = {s['season']: s['cap_hit'] for s in rows}
    fixed = [s for s in c['seasons'] if s['option'] is None and not s['dead_money']]
    for group in (c['seasons'], fixed):
        if c.get('guaranteed_remaining') and c['guaranteed_remaining'] == sum(s['cap_hit'] or 0 for s in group):
            c['guaranteed_remaining'] += sum(news[s['season']] - s['cap_hit'] for s in group if s['season'] in news)
            break
    for s in rows:
        s.update(cap_hit=news[s['season']], tax_figure=news[s['season']], verification=tag, marker=None, figure_basis=basis)
        s['sources'] = list(sources) + s['sources']
        s['detail'] = {'rule_match': rules.get(s['season']), **detail, 'listed': old[s['season']]}


def apply(contracts, th, season, last=None, sup=None, bon=None):
    """Corrects the contracts in place. -> what changed, for the report."""
    sup, bon, done = superseded() if sup is None else sup, bonuses() if bon is None else bon, []
    for c in contracts:
        rows = sorted((s for s in c['seasons'] if not s['dead_money'] and not s['two_way'] and s['cap_hit']), key=lambda s: s['season'])
        for i, r in enumerate(rows):
            p, cap = sup.get(r['season']), (th.get(r['season'], {}).get('salary_cap') or {}).get('value')
            if not p or not cap or cap in p['caps'] or (c.get('date_signed') or '9999') >= p['set'] or r['verification'] == 'hand_checked':
                continue
            if last is None:
                last = last_salaries()
            y = int(r['season'][:4])
            fix = rebuilt([(s['season'], s['cap_hit']) for s in rows[i:]], p['caps'], cap, last.get((c.get('br_id'), f'{y - 1}-{str(y)[2:]}')))
            if not fix:
                continue
            new, share, up, basis = fix
            was = r['cap_hit']
            names = [s['season'] for s in rows[i:]]
            rules = {s: [basis if k == 0 else f"maximum contract from {names[0]}, {int(up * 100)}% raises (year {k + 1})"] for k, s in enumerate(names)}
            _change(c, dict(zip(names, new)), 'rule_confirmed', 'the CBA maximum on the cap as set; the lists still price it off a projected cap',
                    rules, {'projected_cap': {'caps': p['caps'], 'cap': cap, 'source': p['source']}})
            done.append({'player': c['player'], 'team': c['team'], 'season': r['season'], 'was': was, 'now': new[0], 'why': basis})
    for b in bon:
        for c in contracts:
            if c.get('br_id') != b['br_id'] or c['team'] != b['team']:
                continue
            listed = {s['season']: s['cap_hit'] for s in c['seasons'] if not s['dead_money'] and s['season'] in b['before']}
            if not listed or any(v != b['before'][s] for s, v in listed.items()):
                continue                                  # a source has it now, or it is another deal
            _change(c, {s: b['with_bonus'][s] for s in listed}, 'two_source', b['basis'], {}, {'trade_bonus': b['fact']},
                    [{'source': x['source'], 'value': None, 'url': x['url']} for x in b['sources']])
            for s in c['seasons']:
                for x in s['sources']:
                    if x['value'] is None and s['season'] in listed:
                        x['value'] = b['with_bonus'][s['season']]
            first = min(listed)
            done.append({'player': c['player'], 'team': c['team'], 'season': first, 'was': listed[first], 'now': b['with_bonus'][first], 'why': 'trade bonus'})
    return done


def stale(contracts, th, sup=None):
    """The gate: deals still priced off a cap the league has replaced."""
    sup = superseded() if sup is None else sup
    return [f"{c['player']} {s['season']} {s['cap_hit']:,}" for c in contracts for s in c['seasons']
            if s['season'] in sup and s['cap_hit'] and not s['dead_money'] and th.get(s['season'], {}).get('salary_cap', {}).get('value')
            and (c.get('date_signed') or '9999') < sup[s['season']]['set'] and s['cap_hit'] in {round(q * x) for q in SHARES for x in sup[s['season']]['caps']}]
