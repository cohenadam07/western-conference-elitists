"""fill_tax_bills.py — add `tax_bill` and `tax_bill_basis` to the published team payrolls, and nothing else (B40).

Wave 4 (Dec 2026) taught build_history.py to write each team-season's tax bill as GM Savant shows it: the league's
published bill where reported_taxpayers.json has one, else the CBA computation at the share the league charged
(tax_bills.tax_bill). The rows on file were never rebuilt with it: build_history.py rebuilds every salary field from
two source caches (out/history_br.json, out/history_espn.json) that are on no disk (B70), so GM Savant's tax_paid has
stayed the computed bill (LAC 2023-24 $132.3M against the reported $142.4M).

This adds only those two fields, and refreshes the row's three reported_ fields from the same lists, in the rows already in data/team_payroll_history.json, from each row's own tax_owed
and the reported lists, with the same rule, in the place a full rebuild writes them (after reported_source). Every
other field is left byte-for-byte as it was. A later full rebuild writes the same two values.

    python3 fill_tax_bills.py           fill, and say what was filled
    python3 fill_tax_bills.py --check   exit 1 if any row is missing either field or disagrees with the rule
"""
import argparse
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from tax_bills import tax_bill  # noqa: E402

DATA = os.path.join(HERE, 'data')
PAYROLL = os.path.join(DATA, 'team_payroll_history.json')
REPORTED = os.path.join(DATA, 'reported_taxpayers.json')
AFTER = 'reported_source'          # build_history.team_seasons writes tax_bill, tax_bill_basis right after this field


def expected(row, rep):
    return tax_bill(rep.get(row['season'], {}), row['team'], row.get('tax_owed'))


def reported(row, rep):
    """The three reported_ fields as build_history.team_seasons writes them (a season added to the lists, Dec 22, 2026)."""
    rl, f = rep.get(row['season']), row['team']
    if not rl:
        return {'reported_taxpayer': None, 'reported_bill': None, 'reported_source': None}
    bill = (rl.get('bills') or {}).get(f)
    return {'reported_taxpayer': f in rl['teams'], 'reported_bill': bill,
            'reported_source': rl['bills_source'] if bill is not None and rl.get('bills_source') else rl.get('source')}


def fill(teams, rep):
    """teams: {"season|team": row}, rep: reported_taxpayers.json's seasons -> a new dict, the rows with the two fields
    set (inserted after reported_source, as a rebuild orders them); every other field and its order kept."""
    out = {}
    for key, row in teams.items():
        bill, basis = expected(row, rep)
        said = reported(row, rep)
        new = {}
        for k, v in row.items():
            if k in ('tax_bill', 'tax_bill_basis'):
                continue
            new[k] = said.get(k, v)
            if k == AFTER:
                new['tax_bill'], new['tax_bill_basis'] = bill, basis
        if 'tax_bill' not in new:
            raise SystemExit(f'{key}: no {AFTER} field, so not the file build_history.py writes; nothing written')
        out[key] = new
    return out


def off_rule(teams, rep):
    """Every row off the rule: [{'row': "season|team", 'problem': text}]. A row is off when either field is missing, is not
    where a rebuild puts it (right after reported_source), or differs from the rule in value or in type (0, 0.0 and
    False are not the same bill)."""
    bad = []
    for key, row in teams.items():
        keys = list(row)
        if 'tax_bill' not in row or 'tax_bill_basis' not in row:
            bad.append({'row': key, 'problem': 'no tax_bill' if 'tax_bill' not in row else 'no tax_bill_basis'})
            continue
        want = expected(row, rep)
        if json.dumps([row['tax_bill'], row['tax_bill_basis']]) != json.dumps(list(want)):
            bad.append({'row': key, 'problem': f"tax_bill {row['tax_bill']!r} ({row['tax_bill_basis']!r}), the rule gives {want!r}"})
        elif AFTER in row and keys[keys.index(AFTER) + 1:keys.index(AFTER) + 3] != ['tax_bill', 'tax_bill_basis']:
            bad.append({'row': key, 'problem': f'the two fields are not right after {AFTER}'})
        elif any(row.get(k) != v for k, v in reported(row, rep).items()):
            bad.append({'row': key, 'problem': 'the reported_ fields are not what the lists say'})
    return bad


def problems(teams, rep):
    return [f"{b['row']}: {b['problem']}" for b in off_rule(teams, rep)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    teams = json.load(open(PAYROLL))['teams']
    rep = json.load(open(REPORTED))['seasons']
    if a.check:
        bad = problems(teams, rep)
        print('\n'.join(bad[:20]) or f'tax bills: all {len(teams)} rows follow the rule')
        return 1 if bad else 0
    new = fill(teams, rep)
    tmp = PAYROLL + '.tmp'
    json.dump({'teams': new}, open(tmp, 'w'))            # json.dump's defaults, as build_history.team_seasons writes it
    os.replace(tmp, PAYROLL)
    c = Counter(r['tax_bill_basis'] for r in new.values())
    print(f"filled {len(new)} rows: " + ', '.join(f'{k or "no tax"} {v}' for k, v in c.most_common()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
