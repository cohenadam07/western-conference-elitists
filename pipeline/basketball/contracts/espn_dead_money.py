"""espn_dead_money.py — a figure only ESPN lists that is another team's dead money (Adam, Nov 29 2026).

Where a salary comes from ESPN alone (no Basketball-Reference or other second source for that team and season) and it
equals what another team owes the same player that season as dead money, ESPN still carries his old contract: the figure
is not available, so it is left out of payroll, the aprons and the tax, and the row is marked so the audit lists it
(out/auto_switches.json espn_dead_money, the nightly status line, the Control Room line).
Kevin Porter Jr. 2026-27: ESPN has $5,390,700 at Orlando; Milwaukee waived him Oct 19, 2026 and owes that amount.

Equal means within $1,000, the tolerance every ESPN and Basketball-Reference comparison here uses.
"""
import namematch

TOLERANCE = 1000
NOTE = "ESPN's figure is his waived contract (another team's dead money); no source carries his salary here yet"


def _same_player(a, b):
    """One player's two records: his NBA id where both have one, else his Basketball-Reference id, else his name."""
    for k in ('nba_id', 'br_id'):
        if a.get(k) and b.get(k):
            return a[k] == b[k]
    return namematch.norm(a['player']) == namematch.norm(b['player'])


def apply(contracts):
    """Marks the rows the rule catches, in place. -> [{player, team, season, espn, owed_by, owed, waived}]"""
    owed = [(c, s) for c in contracts for s in c['seasons'] if s.get('dead_money') and s.get('cap_hit')]
    found = []
    for c in contracts:
        for s in c['seasons']:
            if s.get('dead_money') or s.get('two_way') or not s.get('cap_hit') or s['verification'] == 'hand_checked':
                continue
            src = s.get('sources') or []
            if not src or {x['source'] for x in src} != {'ESPN'}:
                continue
            espn = src[0]['value']
            hit = next(((d, x) for d, x in owed if x['season'] == s['season'] and x['team'] != s['team']
                        and abs(x['cap_hit'] - espn) <= TOLERANCE and _same_player(c, d)), None)
            if not hit:
                continue
            d, x = hit
            item = {'player': c['player'], 'team': s['team'], 'season': s['season'], 'espn': espn, 'owed_by': x['team'], 'owed': x['cap_hit'],
                    'waived': next((e.get('date') for e in d.get('events') or [] if e['kind'] == 'waived'), None),
                    'url': src[0].get('url')}
            s.update({'cap_hit': None, 'cash': None, 'verification': 'not_available', 'marker': None, 'sources': [],
                      'figure_basis': None, 'tax_figure': None})
            s.pop('tax_figure_basis', None)
            s['detail'] = {'note': NOTE, 'espn_dead_money': item}
            found.append(item)
    return found
