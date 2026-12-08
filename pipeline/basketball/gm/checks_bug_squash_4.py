"""Checks on a built GM Savant (out/ and public/gms) for the Dec 8 2026 bug squash, wave 4. Each fails on the build
before the fix and passes after it.

    python3 -W ignore pipeline/basketball/gm/checks_bug_squash_4.py [repo root of the build]   (default: this repo)

The judges here are this file's own reading of the built files, not the build's code, except the credit gate
(credit.gate), which is the gate the nightly run applies.
"""
import glob
import gzip
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import credit as CR          # noqa: E402
import team_codes as TC      # noqa: E402

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'pipeline', 'basketball', 'gm', 'out')
PUB = os.path.join(ROOT, 'public', 'gms')
TODAY = os.environ.get('GM_ASOF', '2026-12-08')
PLACES = {'POOL', 'DRAFT', 'OPENING', 'RETIRED'}
FAIL = []


def load(p):
    return json.load(gzip.open(p) if p.endswith('.gz') else open(p))


def check(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + (f'  ({detail})' if detail else ''))
    if not ok:
        FAIL.append(name)


def js_round(v):
    return math.floor(v + 0.5)


credit = load(os.path.join(OUT, 'gm_credit.json'))
ten = load(os.path.join(OUT, 'gm_tenures.json'))
games = load(os.path.join(OUT, 'games.json'))
dec = load(os.path.join(OUT, 'gm_decisions.json'))
idx = load(os.path.join(PUB, 'index.json.gz'))


def person(name):
    p = next(p for p in idx['people'] if p['name'] == name)
    return load(os.path.join(PUB, 'g', p['file'] + '.json.gz'))


# B30, B32: one person in charge of each team today, every game credited once and inside his dates
problems, rep = CR.gate(credit, ten, games, TODAY)
check('B30/B32 credit gate: no problems', not problems, f'{len(problems)} problems' + (f'; first: {problems[0]}' if problems else ''))
check('B30 thirty of thirty in charge today', rep.get('in_charge_today') == '30 of 30', rep.get('in_charge_today'))
active = [t for t in ten if t.get('end') is None]
check('B30 every active tenure has no end date', len(active) >= 30 and all(t.get('end_precision') in ('active', 'open') for t in active),
      f"{len(active)} active, {sum(1 for t in active if t.get('end_precision') == 'open')} of them open-ended co-leads")

# B31 hand-checked: Ujiri ran the June 2025 draft; Presti from June 7, 2007
tor = [d for d in dec if d['team'] == 'TOR' and d['type'] == 'draft' and d['agreed'][:4] == '2025']
check('B31 Ujiri credited with Toronto\'s 2025 draft', bool(tor) and all(p['person'] == 'Masai Ujiri' for d in tor for p in d['credit']['people']),
      '; '.join(f"{d.get('player')}: {[p['person'] for p in d['credit']['people']]}" for d in tor))
pr = next((t for t in ten if t['person'] == 'Sam Presti' and t['team'] == 'OKC'), {})
check('B31 Presti\'s start is June 7, 2007', pr.get('start') == '2007-06-07', pr.get('start'))
outside = [d for d in dec for p in d['credit']['people']
           if not any(t['person'] == p['person'] and t['team'] == d['team'] and t['start'] <= d['agreed'] <= (t['end'] or TODAY)
                      for t in ten)]
flagged = [d for d in outside if re.search(r'handover date estimated|vacancy: credited', d['credit'].get('flag') or '')]
check('B31 no decision credited outside its tenure unless flagged', len(outside) == len(flagged), f'{len(outside)} outside, {len(flagged)} of them flagged')
est = [d for d in dec if re.search(r'handover date estimated', d['credit'].get('flag') or '')]
vac = [d for d in dec if re.search(r'vacancy: credited', d['credit'].get('flag') or '')]
print(f"      decisions in an estimated handover window: {len(est)}; credited to a successor over a vacancy: {len(vac)}")

# B36: the 2026 class is too early to grade as it turned out; off-board picks unranked, not "rank 45"
c26 = [d for d in dec if d['type'] == 'draft' and d['agreed'][:4] == '2026']
check('B36 2026 class: no turned-out grade, each with "too early"', bool(c26) and all(d['turned_out'] is None and d.get('turned_out_note', '').startswith('too early') for d in c26),
      f"{sum(1 for d in c26 if d['turned_out'] == 0)} of {len(c26)} graded exactly 0")
board = [d for d in dec if d['type'] == 'draft' and d.get('grade_basis') == 'consensus']
off = [d for d in board if d.get('consensus_rank_math')]
BOARDS = load(os.path.join(OUT, 'boards.json'))
size = lambda d: len(BOARDS[d['agreed'][:4]]['consensus'])
over = [d for d in board if d['consensus_rank'] is not None and d['consensus_rank'] > size(d)]
check('B36 no consensus rank past its board; those picks unranked and flagged', not over and all(
    d['consensus_rank'] is None and any(x.startswith('unranked (board lists') for x in d['low_confidence']) for d in off),
    f'{len(over)} ranks past the board; {len(off)} unranked picks, flagged')
past = [d for d in board for n in [len(BOARDS[d['agreed'][:4]]['consensus'])]
        for r in re.findall(r'rank (\d+)', d.get('at_time_note') or '') if int(r) > n]
check('B36 no note names a rank past its board ("rank 45" on a board of 44)', not past,
      f"{len(past)}: " + '; '.join(f"{d['agreed'][:4]} {d.get('player')}" for d in past[:4]))

# B37: the report's text agrees with the numbers beside it
cards = [(p['name'], c) for p in idx['people'] for c in load(os.path.join(PUB, 'g', p['file'] + '.json.gz'))['spells']]
pop = [c for c in person('Gregg Popovich')['spells'] if c['team'] == 'SAS'][0]
check('B37 Popovich: the Spurs\' five titles, three of them credited to him', 'won 5 titles; he is credited with 3' in pop['report'], re.search(r'His teams won[^.;]*', pop['report']).group(0))
check('B37 no report points to splits "listed below"', not any('listed below' in c['report'] for _, c in cards), 'all cards')
bad = []
for n, c in cards:
    m = re.search(r'trades graded ([+-][\d,]+) at the time and ([+-][\d,]+) as they turned out', c['report'])
    if m:
        t = c['detail']['trades']
        if (int(m.group(1).replace(',', '')), int(m.group(2).replace(',', ''))) != (js_round(t['at_time']), js_round(t['turned_out'])):
            bad.append(f"{n} {c['team']}: {m.group(0)} v {t['at_time']}, {t['turned_out']}")
check('B37 trade totals in the report round as the page rounds them', not bad, '; '.join(bad[:3]))
pg = [d for d in person('Sam Presti')['decisions'] if d['date'] == '2019-07-10' and d['type'] == 'trade']
check('B37 the Paul George trade names Shai Gilgeous-Alexander', bool(pg) and 'Shai Gilgeous-Alexander' in pg[0]['label'], pg[0]['label'] if pg else 'missing')

# B38: ranked only with two finished seasons, each at least half his
early = [(n, c) for n, c in cards if c['ranked'] and (c.get('seasons_counted') or 0) < 2]
check('B38 nobody ranked on under two finished seasons', not early and all('seasons_counted' in c for _, c in cards), '; '.join(f"{n} {c['team']}" for n, c in early[:5]))
aa = [c for c in person('Austin Ainge')['spells'] if c['active']] if any(p['name'] == 'Austin Ainge' for p in idx['people']) else []
check('B38 Austin Ainge: too early to rank', bool(aa) and not aa[0]['ranked'] and aa[0].get('rank_note') == 'too early to rank')
act = {r['name'] for r in idx['boards']['active']} if 'active' in idx['boards'] else set()
check('B38 the active board leaves out Ainge and Wallace', not ({'Austin Ainge', 'Jonathan Wallace'} & act), sorted({'Austin Ainge', 'Jonathan Wallace'} & act))

# B39: the code the team played under
rows = idx['boards']['all']
era = {(r['name'], r.get('team_era')) for r in rows}
check('B39 Whitsitt and Sund under SEA, Bass under CHH/NOH', {('Bob Whitsitt', 'SEA'), ('Rick Sund', 'SEA'), ('Bob Bass', 'CHH/NOH')} <= era,
      sorted(x for x in era if x[0] in ('Bob Whitsitt', 'Rick Sund', 'Bob Bass')))

# B41: the NBA's thirty everywhere
seen = {}
for f in glob.glob(os.path.join(PUB, 'data', '*', '*.json.gz')):
    o = load(f)
    for c in ('team', 'original_owner', 'from', 'to'):
        if c in o['columns']:
            i = o['columns'].index(c)
            for r in o['rows']:
                if r[i] is not None and r[i] not in TC.CANON and r[i] not in PLACES:
                    seen[(o['table'], c, r[i])] = seen.get((o['table'], c, r[i]), 0) + 1
check('B41 Data Room team columns: the thirty only', not seen, '; '.join(f'{k}: {v}' for k, v in list(seen.items())[:6]))
stray = set()


def walk(o, f):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('team', 'original_owner') and isinstance(v, str) and v not in TC.CANON:
                stray.add((os.path.basename(f), k, v))
            else:
                walk(v, f)
    elif isinstance(o, list):
        for v in o:
            walk(v, f)


for f in [os.path.join(PUB, 'index.json.gz')] + glob.glob(os.path.join(PUB, 'g', '*.json.gz')):
    walk(load(f), f)
check('B41 page files: the thirty only', not stray, '; '.join(map(str, sorted(stray)[:6])))
dic = load(os.path.join(PUB, 'data', 'dictionary.json.gz'))
check('B41 the dictionary notes the change', 'BRK, CHO and PHO' in (dic.get('team_codes') or ''))

print(f'\n{len(FAIL)} failed' if FAIL else '\nall passed')
sys.exit(1 if FAIL else 0)
