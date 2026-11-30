"""One line for the Control Room from out/refresh_last.json (refresh.sh)."""
import json
import os

r = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'refresh_last.json')))
if r.get('failed'):
    print(f"failed at {r['failed']}" + (' (Basketball-Reference blocked: held)' if r.get('rc') == 3 else ''))
else:
    print(f"{len(r.get('changes') or [])} changes, {r.get('auto_switched', 0)} auto-switched, {r.get('held', 0)} held, "
          f"{len(r.get('espn_dead_money') or [])} ESPN-only left out as dead money, "
          f"{len(r.get('new_findings') or [])} new rule-check findings")
