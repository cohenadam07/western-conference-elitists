"""taxcheck.py — computed luxury tax against the reported taxpayer lists and bills (data/reported_taxpayers.json).

For every season with a reported list: each reported taxpayer (our bill against the reported one, where published)
and each team we bill that the list does not name (a false positive). Repeater status comes from the reported
lists where they exist (build_history.py), so a wrong guess near the line no longer changes later bills.

A published bill is a mismatch when ours is off by more than the larger of 1% and $0.5M. It used to be 10%, which
hid the biggest misses (B40: LAC 2023-24, $10.1M but 7.1%; GSW 2018-19, $5.0M but 9.7%).

    python3 taxcheck.py            # summary and every mismatch
    python3 taxcheck.py --all      # every taxpayer row
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
T = json.load(open(os.path.join(HERE, 'data', 'team_payroll_history.json')))['teams']
R = json.load(open(os.path.join(HERE, 'data', 'reported_taxpayers.json')))['seasons']
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
TOLERANCE = (0.01, 0.5e6)                         # the larger of 1% of the reported bill and $0.5M


def flagged(ours, reported):
    """Is our bill off the published one by more than the tolerance."""
    return abs(ours - reported) > max(TOLERANCE[0] * reported, TOLERANCE[1])


def check(teams=None):
    rows = []
    for s, rep in sorted(R.items()):
        share = rep.get('charged_share', 1)       # 2019-20: the league charged 85.4% of the CBA penalty
        for k, v in (teams or T).items():
            if v['season'] != s:
                continue
            f, ours = v['team'], (v['tax_owed'] or 0) * share
            listed = f in rep['teams']
            if not listed and not ours:
                continue
            # 2020-21: the league cut every bill for the revenue shortfall, so ours is held against the bill before the cut
            bill = (rep.get('before_cut') or rep.get('bills') or {}).get(f)
            over = v['tax_team_salary'] - TH[s]['tax_level']['value']
            kind = ('false negative' if listed and not ours else 'false positive' if not listed else 'taxpayer found')
            rows.append({'season': s, 'team': f, 'kind': kind, 'ours': ours, 'reported': bill, 'over_line': over,
                         'repeater': v.get('repeater'), 'coverage': v['coverage']})
    return rows


if __name__ == '__main__':
    rows = check()
    found = [r for r in rows if r['kind'] == 'taxpayer found']
    fp = [r for r in rows if r['kind'] == 'false positive']
    fn = [r for r in rows if r['kind'] == 'false negative']
    billed = [r for r in found if r['reported']]
    near = lambda r, tol: abs(r['ours'] - r['reported']) <= max(tol * r['reported'], 0.15e6)
    print(f"{len(R)} seasons with a reported list ({min(R)} to {max(R)}): {len(found) + len(fn)} reported taxpayers, "
          f"{len(found)} found, {len(fn)} missed; {len(fp)} false positives")
    off = [r for r in billed if flagged(r['ours'], r['reported'])]
    print(f"published bills: {len(billed)}; within 2% (or $0.15M) {sum(near(r, .02) for r in billed)}, off by more than "
          f"the larger of 1% and $0.5M {len(off)}; total error ${sum(abs(r['ours'] - r['reported']) for r in billed) / 1e6:.1f}M")
    show = rows if '--all' in sys.argv else fp + fn + off
    for r in sorted(show, key=lambda r: (r['season'], r['team'])):
        rep = f"{r['reported'] / 1e6:7.2f}M" if r['reported'] else '   listed' if r['kind'] != 'false positive' else '        -'
        print(f"  {r['season']} {r['team']} {r['kind']:15} ours {r['ours'] / 1e6:7.2f}M  reported {rep}  "
              f"over the line by ${r['over_line'] / 1e6:6.2f}M  repeater {r['repeater']}  {r['coverage']}")
