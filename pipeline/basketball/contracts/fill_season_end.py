"""fill_season_end.py — rewrite the team payrolls' season-end tax fields from the salary rows on file, and nothing else (B66).

season_end.py decides what Team Salary holds at each team's last regular-season game: which contracts, with whom, and
(B66) a two-way player converted to a standard deal, counted from the conversion (two_way_converted). build_history.py
would write the result on a full rebuild, but that rebuilds every field from two source caches on no disk (B70), as
fill_tax_bills.py explains. These fields depend only on the salary rows, the GM ledger, the CBA thresholds and the
reported lists, and a rebuild run with no roster reproduces them exactly (checked on the rows of Dec 9, 2026: all 1,163
team-seasons, every one of these fields). So they are recomputed that way and written into the rows already on file;
every other field (roster, coverage, moved_in, moved_out, ...) is left byte-for-byte as it was.

    python3 fill_season_end.py           fill, and say what changed
    python3 fill_season_end.py --check   exit 1 if any row differs from what the code computes (a standing check)
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DATA = os.path.join(HERE, 'data')
PAYROLL = os.path.join(DATA, 'team_payroll_history.json')
FIELDS = ('team_salary', 'tax_team_salary', 'last_game', 'two_way_excluded', 'two_way_converted', 'tax_adjustments', 'line',
          'tax_owed', 'tax_rules', 'repeater', 'repeater_basis', 'tax_bill', 'tax_bill_basis')
AFTER = {'two_way_converted': 'two_way_excluded'}     # a field a row may not have yet goes where a rebuild puts it


def computed():
    """{"season|team": the FIELDS} as build_history.team_seasons writes them, from the salary rows on file (no roster)."""
    import build_history as B
    rows = json.load(open(os.path.join(DATA, 'salaries_history.json')))['rows']
    keep = B.DATA
    with tempfile.TemporaryDirectory() as tmp:      # team_seasons writes its file into DATA: a scratch copy, not ours
        shutil.copy(os.path.join(DATA, 'reported_taxpayers.json'), tmp)
        B.DATA = tmp
        try:
            T = B.team_seasons(rows, defaultdict(set))
        finally:
            B.DATA = keep
    return {k: {f: v.get(f) for f in FIELDS} for k, v in T.items()}


def fill(teams, new):
    """The rows with FIELDS replaced from new (key order kept; a field new to a row inserted after AFTER's field)."""
    missing = set(teams) ^ set(new)
    if missing:
        raise SystemExit(f'{len(missing)} team-season(s) in one and not the other ({sorted(missing)[:5]}): nothing written')
    gap = sorted((key, f) for key, row in teams.items() for f in FIELDS if f not in row and f not in AFTER)
    if gap:
        # only a field this change adds has a known place to go; any other missing one means the rows are not what a
        # rebuild writes (review of #145)
        raise SystemExit(f'{len(gap)} season-end field(s) missing from the rows on file ({gap[:3]}): nothing written')
    out = {}
    for key, row in teams.items():
        r = {}
        for k, v in row.items():
            r[k] = new[key][k] if k in FIELDS else v
            for f, after in AFTER.items():
                if k == after and f not in row:
                    r[f] = new[key][f]
        out[key] = r
    return out


def differences(teams, new):
    """{team-season: [fields the rows on file do not have as the code computes them]}; a team-season in only one of the
    two is a difference too ('not in the code' / 'not on file')."""
    out = {k: [f for f in FIELDS if teams[k].get(f) != new[k][f] or f not in teams[k]] for k in teams if k in new
           and any(teams[k].get(f) != new[k][f] or f not in teams[k] for f in FIELDS)}
    out.update({k: ['not in the code'] for k in set(teams) - set(new)})
    out.update({k: ['not on file'] for k in set(new) - set(teams)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    doc = json.load(open(PAYROLL))
    new = computed()
    diff = differences(doc['teams'], new)
    if a.check:
        for k, fs in sorted(diff.items())[:20]:
            print(f'{k}: {", ".join(fs)} differ from season_end.py')
        print(f'{len(diff)} team-season(s) off the code' if diff else f'all {len(doc["teams"])} team-seasons match the code')
        return 1 if diff else 0
    doc['teams'] = fill(doc['teams'], new)
    tmp = PAYROLL + '.tmp'
    json.dump(doc, open(tmp, 'w'))
    os.replace(tmp, PAYROLL)
    print(f'{len(diff)} team-season(s) rewritten: ' + ', '.join(sorted(diff)[:12]) + (' ...' if len(diff) > 12 else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
