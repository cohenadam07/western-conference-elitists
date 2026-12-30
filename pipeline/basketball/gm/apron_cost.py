"""apron_cost.py — what the tools a second-apron team loses have been worth, in points a season (Adam, Dec 23, 2026). Beside the grade, never in it:
the cost already shows as weaker moves, so taking it off would count it twice.

Two tools have added anything on average:
  the mid-level: outside signings by teams over the cap and under both aprons, 2017-18 to the last season, whose first-year pay is above 60% of
    the smaller (taxpayer) mid-level and no more than the full one; day-of grade, per team and season;
  sign-and-trades: men taken in that way since 2010-11 (sign_and_trades.json), day-of net of the taking team, per team and season. James to
    Miami in 2010 is left out: one deal, a quarter of all of it.
The trade limits (no combining pay, no more back than sent) came to nothing on average and are left out; so is the frozen pick, which is
marked where it is (pickledger.frozen). Day-of grades, not how they turned out: few teams, and the second swings with one player.

    python3 apron_cost.py            # after grade.py; prints it
"""
import collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CON = os.path.join(HERE, '..', 'contracts')
FIRST, FIRST_SAT, LEFT_OUT, TEAMS = 2018, 2011, ('jamesle01',), 30


def season(day):
    return int(day[:4]) + (day[5:7] >= '07')


def cost(decisions, contracts, status, lines, deals, last):
    """{'mid_level', 'sign_and_trade', 'total'}, points a team a season."""
    import salary_slots as SAL
    over = {(t, y) for (t, y), s in status.items() if FIRST <= y <= last and s in ('over the cap', 'over the tax')}
    first_pay = {(c['br_id'], c['team'], c['signed']): c['seasons'][0]['pay'] for c in contracts if c['kind'] == 'signing' and c['signed']}
    mid = 0.0
    for d in decisions:
        y = season(d['date'])
        if d['type'] != 'signing' or d['at_time'] is None or (SAL._team(d['team'], y), y) not in over:
            continue
        pay = first_pay.get((d['asset'][7:], d['team'], d['date'])) or first_pay.get((d['asset'][7:], d['team'], d.get('agreed')))
        tax, full = (lines[f'{y - 1}-{str(y)[2:]}'][k]['value'] for k in ('mle_taxpayer', 'mle_non_taxpayer'))
        if pay and 0.6 * tax <= pay <= 1.03 * full:
            mid += d['at_time']
    took = {(x['id'], x['year']) for x in deals if FIRST_SAT - 1 <= x['year'] < last and x['id'][7:] not in LEFT_OUT}
    seen, sat = set(), 0.0
    for d in decisions:
        if d['type'] in ('trade', 'sign-and-trade') and d['at_time'] is not None and d['tx'] not in seen:
            if any((a, int(d['date'][:4])) in took for a in d.get('in') or []):
                sat += d['at_time']
                seen.add(d['tx'])
    a, b = mid / len(over), sat / (TEAMS * (last - FIRST_SAT + 1))
    return {'mid_level': a, 'sign_and_trade': b, 'total': a + b, 'team_seasons': len(over), 'sign_and_trades': len(seen)}


def main():
    import grade as G
    J = lambda *p: json.load(open(os.path.join(*p)))
    st = {(k.split('|')[1], int(k[:4]) + 1): r['apron_status'] for k, r in J(CON, 'data', 'gm_feed', 'apron_status.json')['teams'].items()}
    return cost(J(G.OUT, 'gm_decisions.json'), J(G.OUT, 'contract_grades.json')['contracts'], st, J(CON, 'cba_thresholds.json')['seasons'],
                J(HERE, 'sign_and_trades.json')['deals'], G.NOW_SEASON - 1)


if __name__ == '__main__':
    print({k: round(v, 1) for k, v in main().items()})
