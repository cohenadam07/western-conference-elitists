"""One line for the Control Room from out/refresh_last.json (refresh.sh)."""
import json
import os
import sys

if len(sys.argv) > 1:          # complete: the state and the line of the Control Room's contracts-complete check
    i = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'incomplete.json')))
    print(i['status'] if sys.argv[1] == 'state' else i['line'])
    sys.exit(0)
r = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'refresh_last.json')))
if r.get('failed'):
    print(f"failed at {r['failed']}" + (' (Basketball-Reference blocked: held)' if r.get('rc') == 3 else ''))
else:
    print(f"{len(r.get('changes') or [])} changes, {r.get('auto_switched', 0)} auto-switched, {r.get('held', 0)} held, "
          f"{len(r.get('espn_dead_money') or [])} ESPN-only left out as dead money, "
          f"{len(r.get('new_findings') or [])} new rule-check findings. Payroll: {r.get('incomplete', 'not checked')}")
