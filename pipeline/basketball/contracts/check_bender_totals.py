"""check_bender_totals.py — our team-season sums against the team totals Patricia Bender prints (Module 3 check).

Bender totals her own listed salaries, counting one-year minimums at their cap amount, so this checks our parsing and
matching, not the CBA. Compares the sum of rows we file under the team (team_salary_listed, amnestied excluded)."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'research', 'contract-tab', 'module0'))
import bender  # noqa: E402
from build_history import franchise_bender  # noqa: E402
from fetch import get  # noqa: E402

T = json.load(open(os.path.join(HERE, 'data', 'team_payroll_history.json')))['teams']
LINE = re.compile(r'^\s{0,3}((?:[A-Z][\w.]*\s){1,3}(?:' + '|'.join(bender.NICK) + r'))\b.*?Total:?\s*\$([\d,]+)')
res, asof = [], {}
for code in bender.FILES:
    s = bender.season(code)
    c, b = get(bender.url_of(code), offline=True)
    if c != 200:
        continue
    t = b.decode('latin1')
    m = re.search(r'Based on the rosters (?:for|as of) ([\d/]+)', t)
    asof[s] = m.group(1) if m else None
    for line in t.splitlines():
        m = LINE.match(line)
        if m:
            f = franchise_bender(m.group(1), s)
            ours = (T.get(f'{s}|{f}') or {}).get('team_salary_listed')
            if ours is not None:
                res.append((s, f, int(m.group(2).replace(',', '')), ours))
d = [abs(a - b) for _, _, a, b in res]
# The same rows with Bender's own figure wherever she lists one (one-year minimums at their counted amount): separates
# how rows are built and placed from which figure is chosen (ESPN's cap hit is used where it and Bender differ).
H = json.load(open(os.path.join(HERE, 'data', 'salaries_history.json')))['rows']
own = {}
for r in H:
    if r.get('amnesty') or not r['cap_hit']:
        continue
    bv = next((x['value'] for x in r['sources'] if x['source'] == 'Patricia Bender'), None)
    v = r['cap_hit'] if (bv is None or r['detail'].get('one_year_minimum')) else bv
    own[(r['season'], r['team'])] = own.get((r['season'], r['team']), 0) + v
d2 = [abs(a - own.get((s, f), 0)) for s, f, a, _ in res]
print(f"with Bender's own figure on every row she lists: {sum(x == 0 for x in d2)} exact, {sum(x <= 1000 for x in d2)} within "
      f"$1,000, {sum(x <= 1e6 for x in d2)} within $1M, {sum(x > 5e6 for x in d2)} over $5M")
print(f'{len(res)} team-seasons with a printed total: {sum(x == 0 for x in d)} exact, {sum(x <= 1000 for x in d)} within $1,000, '
      f'{sum(x <= 1_000_000 for x in d)} within $1M, {sum(x > 5_000_000 for x in d)} over $5M')
for s, f, a, b in sorted(res, key=lambda x: -abs(x[2] - x[3]))[:8]:
    print('  ', s, f, 'Bender', a, 'ours', b, 'diff', b - a)
print('roster dates:', {k: v for k, v in asof.items()})
