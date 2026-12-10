"""tax_bills.py — the one rule for a team-season's tax bill as GM Savant shows it (tax_paid; B40).

Used by build_history.team_seasons (a full payroll rebuild) and fill_tax_bills.py (the same two fields added to the
published rows without a rebuild). No imports beyond re, so either can use it without loading the other's sources.
"""
import re

ESTIMATE = re.compile(r'\bestimate', re.I)


def tax_bill(rl, team, tax_owed):
    """A team-season's tax bill as GM Savant shows it (tax_paid; B40): the published bill where reported_taxpayers.json
    has one ('reported', or 'reported (estimate)' where its basis says estimate: 2018-19, 2023-24), else the bill
    computed from the CBA at the share the league charged that season (2019-20: 85.4%) ('computed'). (None, None)
    with neither. tax_owed stays the CBA computation."""
    bill = (rl.get('bills') or {}).get(team)
    if bill is not None:
        return bill, 'reported (estimate)' if ESTIMATE.search(rl.get('basis') or '') else 'reported'
    if tax_owed is None:
        return None, None
    return int(round(tax_owed * rl.get('charged_share', 1))), 'computed'
