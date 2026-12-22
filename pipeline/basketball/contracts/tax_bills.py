"""tax_bills.py — the one rule for a team-season's tax bill as GM Savant shows it (tax_paid; B40).

Used by build_history.team_seasons (a full payroll rebuild) and fill_tax_bills.py (the same two fields added to the
published rows without a rebuild). No imports beyond re, so either can use it without loading the other's sources.
"""
import re

ESTIMATE = re.compile(r'\bestimate', re.I)


def tax_bill(rl, team, tax_owed):
    """A team-season's tax bill as GM Savant shows it (tax_paid; B40): the published bill where reported_taxpayers.json
    has one ('reported', or 'reported (estimate)' where its basis says estimate, 2023-24 on, or the season's estimates
    name the team, 2009-10 and 2010-11), else the bill
    computed from the CBA at the share the league charged that season (2019-20: 85.4%) ('computed'). (None, None)
    with neither. tax_owed stays the CBA computation.
    B66: a team the season's complete list does not name paid no tax, so a computed bill for it is shown as 0 ('reported
    list: no tax'); its tax_owed keeps the computation, which taxcheck.py still counts as a false positive. New Orleans,
    2024-25: our rows put it $78k under the line before Brandon Boston Jr.'s conversion ($596,581) and $518k over after;
    ESPN's Bobby Marks had it $1.4M over before the Theis trade and under after, and it paid none."""
    bill = (rl.get('bills') or {}).get(team)
    if bill is not None:
        guess = team in rl['estimates'] if 'estimates' in rl else ESTIMATE.search(rl.get('basis') or '')      # estimates: only these teams
        return bill, 'reported (estimate)' if guess else 'reported'
    if tax_owed is None:
        return None, None
    if tax_owed and rl.get('complete_list') and team not in rl.get('teams', ()):
        return 0, 'reported list: no tax'
    return int(round(tax_owed * rl.get('charged_share', 1))), 'computed'
