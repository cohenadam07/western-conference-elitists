"""
contract_grades.py: tonight's grade of every contract against what it costs (B457, Dec 22 2026).

The market model (../contracts/gm_model.py) had been run by hand, so a deal signed since had no grade and a deal's seasons to come
were not in the one it had. It now runs in each rebuild, on the contracts on file, into out/contract_grades.json, which
salary_slots.py reads. The gate: the model is the same, so the seasons already finished must come out as they did in the copy in
the repo. If deals go missing or finished seasons move, an input is missing (the game tables a mid-season projection needs), and
the rebuild stops before anything is published.

    python3 contract_grades.py        # after ledger.py -> out/contract_grades.json
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
CONTRACTS = os.path.join(HERE, '..', 'contracts')
MAY_GO, MAY_MOVE, MOVED = 0.01, 0.02, 10.0          # shares of the deals that may leave the list, or whose finished seasons move by this many points


def gate(new, old):
    """What is wrong with tonight's grades, against the copy in the repo: a list of reasons, empty when they hold."""
    key = lambda c: (c['br_id'], c['team'], c['signed'])
    N, O, bad = {key(c): c for c in new}, {key(c): c for c in old}, []
    gone = [k for k in O if k not in N]
    if len(gone) > MAY_GO * len(O):
        bad.append(f'{len(gone)} of {len(O)} deals lost their grade, {", ".join(k[0] for k in gone[:5])} among them')
    both = [k for k in O if k in N and O[k].get('grade_turned_out') is not None and N[k].get('seasons_done') == O[k].get('seasons_done')]
    moved = [k for k in both if N[k]['grade_turned_out'] is None or abs(N[k]['grade_turned_out'] - O[k]['grade_turned_out']) > MOVED]
    if len(moved) > MAY_MOVE * max(1, len(both)):
        bad.append(f'{len(moved)} of {len(both)} deals moved more than {MOVED:.0f} points over seasons already finished, {", ".join(k[0] for k in moved[:5])} among them')
    return bad


def main():
    os.environ['GM_OUT'] = OUT
    sys.path.insert(0, CONTRACTS)
    import gm_model
    import salary_slots as SAL
    gm_model.main(OUT)
    p = os.path.join(OUT, 'contract_grades.json')
    new, old = json.load(open(p)), json.load(open(os.path.join(SAL.DATA, SAL.FILES['grades'])))
    bad = gate(new['contracts'], old['contracts'])
    if bad:
        os.replace(p, p + '.refused')
        raise SystemExit('contract grades: ' + '; '.join(bad))
    ahead = sum(any(s.get('to_come') for s in c['seasons']) for c in new['contracts'])
    print(f"contract grades: {len(new['contracts'])} deals on contracts of {new['as_of']}, {ahead} of them with seasons to come")


if __name__ == '__main__':
    main()
