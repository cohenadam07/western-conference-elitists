"""rulings.py — league rulings that change a contract after it was signed (data/rulings.json; B243).

The NBA cut Gary Trent Jr.'s four-year deal with Milwaukee to one season on Dec 19, 2026 and kept the other three on the
Bucks' cap. The sources go on listing the old deal (or drop it), so the ruling decides: the struck seasons leave his
contract and become dead money, on the team's books, for a player it no longer has. It holds whatever a source lists: the
old deal, dead money of its own, or nothing."""
import json
import os

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'rulings.json')


def load():
    return json.load(open(FILE))['rulings'] if os.path.exists(FILE) else []


def apply(contracts, as_of, season, rulings=None):
    """Splits each ruled contract in place. -> the rulings that applied."""
    done = []
    for r in load() if rulings is None else rulings:
        owed = {s: v for s, v in r['counts'].items() if s >= season}
        his = [c for c in contracts if c.get('br_id') == r['br_id'] and c['team'] == r['team']]
        # the deal the ruling is about, not a later one: it runs in the seasons struck or was signed before the ruling
        live = [c for c in his if not all(s['dead_money'] for s in c['seasons']) and (c.get('date_signed') or '') <= r['ruled']]
        for c in live:
            c['seasons'] = [s for s in c['seasons'] if s['season'] < r['voided_from']]
            left = [s['cap_hit'] for s in c['seasons'] if s['season'] >= season]
            c.update(years=r['years'], total_value_reported=r['total'],
                     guaranteed_remaining=sum(left) if left and None not in left else None,
                     events=[{**e, 'years': r['years'], 'total_reported': r['total']} if e['kind'] == 'contract' and e.get('years') == r['original']['years']
                             and e.get('total_reported') == r['original']['total'] else e for e in c.get('events') or []],
                     ruling={k: r.get(k) for k in ('ruled', 'short', 'url', 'sources', 'original', 'no_trade', 'no_return')})
        for c in his:                                  # a source's own dead-money rows for the struck seasons: the ruling's stand
            c['seasons'] = [s for s in c['seasons'] if not (s['dead_money'] and s['season'] in r['counts'])]
        contracts[:] = [c for c in contracts if c['seasons']]
        if not owed:
            continue
        who = next(iter(his), {})
        src = r['counts_source']
        contracts.append({
            'player': r['player'], 'nba_id': who.get('nba_id'), 'id_matched_by': who.get('id_matched_by'), 'br_id': r['br_id'],
            'espn_id': who.get('espn_id'), 'team': r['team'], 'type': 'dead money', 'type_basis': 'league ruling', 'date_signed': None,
            'years': None, 'sign_and_trade': False, 'how_signed': None, 'total_value_reported': None,
            'guaranteed_remaining': sum(owed.values()), 'events': [{'kind': 'voided', 'date': r['ruled']}], 'contract_check': None,
            'seasons': [{'season': s, 'team': r['team'], 'cap_hit': v, 'cash': None, 'option': None, 'guarantee': None,
                         'dead_money': True, 'two_way': False, 'verification': 'reported', 'marker': None,
                         'sources': [{'source': src['source'], 'value': v, 'url': src['url']}], 'as_of': as_of,
                         'figure_basis': f"{src['source']} team list, {src['listed']} ({r['counts_basis']})", 'tax_figure': v,
                         'detail': {'ruling': {'ruled': r['ruled'], 'url': r['url']}, 'note': r['dead_note']}}
                        for s, v in sorted(owed.items())]})
        done.append(r)
    return done
