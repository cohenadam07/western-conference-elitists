"""charges.py — what a waived player still counts, and contracts the lists should have dropped (B451).

Basketball-Reference and ESPN can go on listing a contract that ended (an option turned down in June, a non-guaranteed deal
cut before it counted), list a waived player at his full salary when he gave some back or only earned some days of it, or
leave out what a team still owes. Dec 22, 2026: fourteen such rows, on eleven teams.

data/reported_charges.json has each one with its source. 'listed' is what the lists show (nothing when they leave him out)
and 'counts' what is on that team's cap: 0 takes the season off. An entry stops applying once a list shows another figure."""
import json
import os

import max_deals

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'data', 'reported_charges.json')


def load(path=FILE):
    with open(path) as f:
        return json.load(f)


def _added(e, as_of):
    rows = [{'season': s, 'team': e['team'], 'cap_hit': v, 'cash': None, 'option': None, 'guarantee': None, 'dead_money': True, 'two_way': False,
             'verification': 'reported', 'marker': None, 'sources': [{'source': x['source'], 'value': v, 'url': x['url']} for x in e['sources']],
             'detail': {'reported_charge': True}, 'as_of': as_of, 'figure_basis': e['fact'], 'tax_figure': v} for s, v in sorted(e['counts'].items())]
    return {'player': e['player'], 'nba_id': e['nba_id'], 'id_matched_by': 'by hand (reported_charges.json)', 'br_id': e['br_id'],
            'guaranteed_remaining': sum(e['counts'].values()), 'how_signed': None, 'espn_id': None, 'team': e['team'], 'type': 'dead money',
            'type_basis': 'reported', 'date_signed': None, 'years': None, 'total_value_reported': None, 'sign_and_trade': False,
            'events': [{'kind': 'waived', 'date': e['waived']}], 'seasons': rows, 'contract_check': None}


def apply(contracts, as_of, data=None):
    """Corrects the contracts in place. -> what changed."""
    done = []
    for e in (data or load())['charges']:
        mine = [c for c in contracts if e['nba_id'] == c.get('nba_id') and any(s['team'] == e['team'] and not s['two_way'] for s in c['seasons'])]
        if not e['listed']:
            if mine or as_of < e['waived']:
                continue                                  # a list has him on this team now
            contracts.append(_added(e, as_of))
            done.append({'player': e['player'], 'team': e['team'], 'was': None, 'now': sum(e['counts'].values())})
            continue
        for c in mine:
            rows = [s for s in c['seasons'] if s['season'] in e['listed'] and not s['two_way']]
            if len(rows) != len(e['listed']) or any(s['cap_hit'] != e['listed'][s['season']] for s in rows):
                continue
            was = sum(s['cap_hit'] for s in rows)
            if e.get('two_way'):
                for x in rows:
                    x.update(two_way=True, cap_hit=0, tax_figure=None, verification='cba', option=None, figure_basis=None,
                             sources=[{'source': y['source'], 'value': 0, 'url': y['url']} for y in e['sources']],
                             detail={'two_way_pay': e['two_way'], 'note': 'two-way pay never counts on the cap (Art. VII s.4(j))'})
                c['type'], c['guaranteed_remaining'] = 'two-way', None
            elif any(e['counts'].values()):
                max_deals._change(c, e['counts'], 'reported', e['fact'], {'reported_charge': True}, sources=e['sources'])
            else:
                c['seasons'] = [s for s in c['seasons'] if s not in rows]
                if not c['seasons']:
                    contracts.remove(c)
            done.append({'player': e['player'], 'team': e['team'], 'was': was, 'now': sum(e['counts'].values())})
    return done
