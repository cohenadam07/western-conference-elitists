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

_ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]          # [root] [--detail]
ROOT = os.path.abspath(_ARGS[0]) if _ARGS else os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'pipeline', 'basketball', 'gm', 'out')
PUB = os.path.join(ROOT, 'public', 'gms')


def build_asof(root, env=os.environ):
    """The day the checked build is as of: GM_ASOF when set (an as-of rebuild), else the day credit.py built the credit
    for (out/credit_gate.json 'as_of'), else the as-of the build wrote in data/gm-refresh.json (gm_update.py's heartbeat,
    for a build from before that field). Never the clock and never a typed day: until Dec 9 2026 this defaulted to
    2026-12-08, so the credit gate failed on any later build (31 'credited outside his dates'). The heartbeat's day is
    Eastern while credit.py's is the runner's (UTC), so from 00:00 to 05:00 UTC the two differ (review of #138)."""
    if env.get('GM_ASOF'):
        return env['GM_ASOF'], 'GM_ASOF'
    gate = os.path.join(root, 'pipeline', 'basketball', 'gm', 'out', 'credit_gate.json')
    if os.path.exists(gate) and json.load(open(gate)).get('as_of'):
        return json.load(open(gate))['as_of'], 'out/credit_gate.json'
    beat = os.path.join(root, 'data', 'gm-refresh.json')
    if not os.path.exists(beat):
        raise SystemExit(f'no as-of date: set GM_ASOF or build first ({beat} is missing)')
    return json.load(open(beat))['asof'], 'data/gm-refresh.json'


TODAY, TODAY_FROM = build_asof(ROOT)
print(f'as of {TODAY} ({TODAY_FROM})')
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


def sourced_start(t):
    # the start the sources give: the one a handover rule moved is kept in start_sourced, or is the window's last day
    if t.get('start_sourced'):
        return t['start_sourced']['start']
    if t.get('start_precision') == 'estimated' and t.get('start_window'):
        return t['start_window'][1]
    return t['start']


byid = {t['tenure_id']: t for t in ten}
outside = [d for d in dec for p in d['credit']['people']
           if not (sourced_start(byid[p['tenure_id']]) <= d['agreed'] <= (byid[p['tenure_id']]['end'] or TODAY))]
flagged = [d for d in outside if d['credit'].get('flag')]
check('B31 every decision credited outside the sourced dates is flagged', len(outside) == len(flagged) and len(outside) > 0,
      f'{len(outside)} outside the sourced dates, {len(flagged)} of them flagged')
dr = [r for f in glob.glob(os.path.join(PUB, 'data', 'gm_decisions', '*.json.gz')) for o in [load(f)] for r in o['rows']]
cols = load(glob.glob(os.path.join(PUB, 'data', 'gm_decisions', '*.json.gz'))[0])['columns']
lc = cols.index('low_confidence')
n_flag = sum(1 for d in dec if d['credit'].get('flag'))
n_shown = sum(1 for r in dr if 'credit: ' in (r[lc] or ''))
check('B31 every credit flag reaches the Data Room (low_confidence "credit: ...")', n_flag > 0 and n_shown == n_flag, f'{n_shown} of {n_flag}')
pg_flag = sum(1 for f in glob.glob(os.path.join(PUB, 'g', '*.json.gz')) for x in load(f).get('decisions', []) if any(str(y).startswith('credit: ') for y in x.get('low_confidence') or []))
check('B31 credit flags reach the page files', pg_flag > 0, f'{pg_flag} page rows')
vt = [t for t in ten if t.get('handover') == 'vacancy']
tt = load(os.path.join(PUB, 'data', 'gm_tenures', 'all.json.gz'))
tstart = {r[tt['columns'].index('tenure_id')]: (r[tt['columns'].index('start')], r[tt['columns'].index('start_precision')]) for r in tt['rows']}
moved = [(t['person'], tstart.get(t['tenure_id'])) for t in vt if tstart.get(t['tenure_id'], (None,))[0] != sourced_start(t)]
check('B31 a vacancy credited to the successor leaves his published start as sourced', bool(vt) and not moved, f'{len(vt)} vacancies; moved: {moved[:3]}')
two = []
for f, segs in credit.items():
    for sg in segs:
        for p in sg['people']:
            two.append((p['tenure_id'], byid[p['tenure_id']]['person'], f, sg['from'], sg['to'] or TODAY))
bypers = {}
for x in two:
    bypers.setdefault(x[1], []).append(x)
dbl = sorted({(n, a[2], b[2], max(a[3], b[3])) for n, xs in bypers.items() for a in xs for b in xs
              if a[2] != b[2] and a[3] <= b[4] and b[3] <= a[4]})
check('B31 nobody credited at two teams on the same day', not dbl, '; '.join(f'{n} {a}+{b} from {d}' for n, a, b, d in dbl[:4]))
est = [d for d in dec if re.search(r'handover date estimated', d['credit'].get('flag') or '')]
vac = [d for d in dec if re.search(r'vacancy: credited', d['credit'].get('flag') or '')]
print(f"      decisions in an estimated handover window: {len(est)}; credited to a successor over a vacancy: {len(vac)}")

# B36: a class before July 1 after its first season is too early to grade as it turned out (grade.py's rule); off-board
# picks unranked, not "rank 45". (It named the 2026 class until the review of #138: that would fail for good in July 2027.)
early_y = sorted({int(d['agreed'][:4]) for d in dec if d['type'] == 'draft' and TODAY < f"{int(d['agreed'][:4]) + 1}-07-01"})
c26 = [d for d in dec if d['type'] == 'draft' and int(d['agreed'][:4]) in early_y]
check(f'B36 classes too early to grade ({", ".join(map(str, early_y)) or "none today"}): no turned-out grade, each with "too early"',
      all(d['turned_out'] is None and d.get('turned_out_note', '').startswith('too early') for d in c26),
      f"{sum(1 for d in c26 if d['turned_out'] == 0)} of {len(c26)} graded exactly 0")
late = [d for d in dec if d['type'] == 'draft' and int(d['agreed'][:4]) not in early_y and d.get('turned_out_note', '').startswith('too early')]
check('B36 no class past its first July is still "too early"', not late, f"{len(late)}: " + '; '.join(f"{d['agreed'][:4]} {d.get('player')}" for d in late[:3]))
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

# B38, changed Dec 22 2026 (Adam: rank everyone on what they have done so far). A job is ranked if he was in charge for a game
# or made a move; under two finished seasons it is ranked and labelled short; with neither it is listed apart.
spells = [(p['name'], s) for p in idx['people'] for s in p['spells']]
key = lambda n, r: (n, r['team'], r['start'])
un = idx.get('unranked') or []
listed = {key(r['name'], r) for r in un}
boards = {b: {key(r['name'], r) for r in idx['boards'][b]} for b in ('all', 'active', 'at_time')}
wrong = [n for n, c in cards if c['ranked'] != (c['seasons'] > 0.001 or c['n_decisions'] > 0)]
check('B38 ranked exactly when in charge for a game or a move', not wrong, wrong[:5])
wrong = [n for n, c in cards if c['short'] != (c['seasons_counted'] < 2)]
check('B38 every job under two finished seasons is labelled short', not wrong and any(c['short'] for _, c in cards), wrong[:5])
want = {key(n, s) for n, s in spells if s['ranked']}
check('B38 every ranked job is on the full boards, every other listed apart', boards['all'] == boards['at_time'] == want and listed == {key(n, s) for n, s in spells} - want
      and all(r['rank_note'] == 'no games or moves while in charge' for r in un), f"{len(want)} ranked, {len(un)} apart")
now = {key(n, s) for n, s in spells if s['active']}
check('B38 every GM in office is ranked', boards['active'] == now, sorted(now ^ boards['active'])[:5])
noone = [n for n, c in cards if c['ranked'] and (c['pct_all'] is None or c['pct_blended'] is None)]
check('B38 every ranked card has its percentiles', not noone, noone[:5])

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
KEEP = {'source_text', 'text', 'says', 'source', 'sources', 'url', 'team_codes', 'team_aliases'}
loose = {}


def words(o, f, key=None):
    if isinstance(o, dict):
        for k, v in o.items():
            if k not in KEEP:
                words(v, f, k)
    elif isinstance(o, list):
        for v in o:
            words(v, f, key)
    elif TC.stray(o):
        loose.setdefault((os.path.basename(os.path.dirname(f)), key), o[:90])


for f in [os.path.join(PUB, 'index.json.gz')] + glob.glob(os.path.join(PUB, 'g', '*.json.gz')):
    words(load(f), f)
for f in glob.glob(os.path.join(PUB, 'data', '*', '*.json.gz')):
    o = load(f)
    if 'columns' not in o:
        continue
    for i, c in enumerate(o['columns']):
        if c.endswith('_id') or c in ('id', 'asset', 'source', 'sources', 'text'):
            continue
        for r in o['rows']:
            if TC.stray(r[i]):
                loose.setdefault((o['table'], c), r[i][:90])
check('B41 no BRK, CHO or PHO in text a reader sees (ids and source lines aside)', not loose, '; '.join(f'{k}: {v}' for k, v in list(loose.items())[:4]))
dic = load(os.path.join(PUB, 'data', 'dictionary.json.gz'))
check('B41 the dictionary notes the change', 'BRK, CHO and PHO' in (dic.get('team_codes') or ''))

# B40: tax_paid says which bill it is, in this build
pay = load(os.path.join(ROOT, 'pipeline', 'basketball', 'contracts', 'data', 'team_payroll_history.json'))
bill = any('tax_bill' in r for r in pay['teams'].values())
note = dic.get('tax_paid') or ''
check('B40 the dictionary says which tax bill GM Savant uses in this build', bool(note) and (('still the bill computed' in note) != bill),
      ('payroll history has published bills; ' if bill else 'payroll history not rebuilt; ') + note[:70])

# B37: the report's other figures round as the page does
badi = []
for n, c in cards:
    m = re.search(r'what he inherited: (-?[\d,]+)\)', c['report'])
    if m and int(m.group(1).replace(',', '')) != js_round(c['inherited']['0.05']):
        badi.append(f"{n}: {m.group(1)} vs {c['inherited']['0.05']}")
check('B37 "what he inherited" in the report rounds as the card does', not badi, '; '.join(badi[:3]))

# Reply 08 (Dec 9 2026): a successor named the day the outgoing head's exit was announced has those days in full, flagged
sil = [d for d in dec if d['type'] == 'coach hire' and d.get('coach_id') == 'silasst01c' and d['team'] == 'HOU']
check("R08 Silas's Houston hire (2020) is Stone's in full, still flagged",
      len(sil) == 1 and [(p['person'], p['weight']) for p in sil[0]['credit']['people']] == [('Rafael Stone', 1.0)]
      and 'successor named the same day' in (sil[0]['credit'].get('flag') or ''), sil[0]['credit'] if sil else 'missing')
byid = {t['tenure_id']: t for t in ten}
split = [f"{f} {s['from']}..{s['to']}" for f, segs in credit.items() for s in segs if len(s['people']) > 1 and CR.named_the_same_day(s, s['people'], byid)]
moved = [f"{f} {s['from']}" for f, segs in credit.items() for s in segs if s.get('named_same_day')]
check('R08 no day split between a head whose exit was announced and the successor named that day', not split and bool(moved),
      f"{len(moved)} handovers to the successor; still split: {split[:4]}")
# Reply 08: "not retained" is a firing, flagged with what the source says
nr = {d['coach_id']: d for d in dec if d['type'] == 'coach firing' and (d.get('coach_id'), d['date']) in (('brooksc01c', '2021-06-16'), ('silasst01c', '2023-04-10'))}
check('R08 "not retained" listed as a firing, flagged as the source says (Brooks 2021, Silas 2023)',
      set(nr) == {'brooksc01c', 'silasst01c'} and 'contract not renewed' in nr['brooksc01c']['low_confidence']
      and 'option declined' in nr['silasst01c']['low_confidence'] and all(d['turned_out'] is None and d['turned_out_note'] for d in nr.values()),
      '; '.join(f"{k} {d['date']} {d['low_confidence']} {d.get('turned_out_note')}" for k, d in nr.items()) or 'missing')

# B549: summer handovers dated from the press. Hand-checked: who made the move, and moves made while nobody had the job
def who(kind, team, day, has):
    d = [d for d in dec if d['type'] in kind and d['team'] == team and d['agreed'] == day and has(d)]
    return [p['person'] for p in d[0]['credit']['people']] if len(d) == 1 else f'{len(d)} moves'


DRAFTED, DEALT = ('draft',), ('trade', 'sign-and-trade')
hand = [('Chris Paul, New Orleans 2005', DRAFTED, 'NOP', '2005-06-28', lambda d: d['player'] == 'Chris Paul', ['Allan Bristow']),
        ('Karl-Anthony Towns, Minnesota 2015', DRAFTED, 'MIN', '2015-06-25', lambda d: d['player'] == 'Karl-Anthony Towns', ['Flip Saunders']),
        ('Andrei Kirilenko, Utah 1999', DRAFTED, 'UTA', '1999-06-30', lambda d: d['player'] == 'Andrei Kirilenko', ['Scott Layden']),
        ('Kwame Brown, Washington 2001', DRAFTED, 'WAS', '2001-06-27', lambda d: d['player'] == 'Kwame Brown', ['Michael Jordan']),
        ('Mark Jackson, New York 1987', DRAFTED, 'NYK', '1987-06-22', lambda d: d['player'] == 'Mark Jackson', [])]
off = [f'{n}: {got}, not {want}' for n, k, t, day, has, want in hand for got in [who(k, t, day, has)] if got != want]
check('B549 five summer moves go to the head of that day (or nobody)', not off, '; '.join(off))

# B550: a pick is the team's it was made for. Read here from the transactions alone: a drafted man traded within the summer, by the days between
import datetime as _dt          # noqa: E402
import facts                    # noqa: E402
moves = {}
for e in load(os.path.join(OUT, 'ledger_events.json')):
    if e['kind'] in ('trade', 'sale') and e['asset'].startswith('player:'):
        moves.setdefault(e['asset'][7:], []).append(e)
days = lambda a, b: (_dt.date.fromisoformat(b) - _dt.date.fromisoformat(a)).days
late = []
for d in dec:
    if d['type'] == 'draft':
        for e in moves.get(d['player_br'], []):
            if 25 < days(d['date'], e['date']) < 100 and e['to'] == d['team'] and not facts.RIGHTS_DEALS.get(('player:' + d['player_br'], e['date'], e['from']), (False,))[0]:
                late.append(f"{d['player']} {d['date'][:4]} {d['team']}, traded there {e['date']}")
check('B550 no pick is credited to a team that traded for him weeks later', not late, '; '.join(late[:5]))
picks = {(d['date'][:4], d['slot']): d for d in dec if d['type'] == 'draft'}
want = {('2014', 1): 'CLE', ('1999', 2): 'MEM', ('1982', 3): 'UTA', ('2004', 30): 'ORL', ('2023', 52): 'PHO', ('2022', 22): 'MIN', ('2019', 4): 'ATL', ('2021', 51): 'LAC',
        ('1996', 13): 'LAL', ('1999', 5): 'IND', ('2020', 34): 'OKC', ('2008', 45): 'PHO', ('2020', 30): 'MEM'}
off = [f"{y} No. {n} {picks[(y, n)]['player']}: {picks[(y, n)]['team']}, not {t}" for (y, n), t in want.items() if picks[(y, n)]['team'] != t]
check('B550 thirteen picks by hand, late trades and draft-night deals', not off, '; '.join(off))
# what he became moves with the later trade: Utah gave up the player Dominique Wilkins became, not the No. 3 slot
nique = [d for d in dec if d['type'] == 'trade' and d['agreed'] == '1982-09-02' and d['team'] in ('UTA', 'ATL') and 'player:wilkido01' in d['in'] + d['out']]
g = {d['team']: d['turned_out'] for d in nique}
check('B550 the later trade carries what he became (Wilkins, 1982)', len(g) == 2 and g['ATL'] > 1000 > 0 > g['UTA'], str(g))
# B551: one person, one spelling
check('B551 no second Pete D\'Alessandro', not [t for t in ten if 'llesandro' in t['person']], '')

print(f'\n{len(FAIL)} failed' if FAIL else '\nall passed')
if FAIL and '--detail' in sys.argv:
    # the cloud job's Control Room line is out/control_detail.txt, written by the refresh before these checks: without
    # this a failure read as the usual "warning: ... unconfirmed" (review of #138)
    p = os.path.join(OUT, 'control_detail.txt')
    was = open(p).read() if os.path.exists(p) else ''
    open(p, 'w').write(f"bug-squash checks: {len(FAIL)} failed ({'; '.join(FAIL[:3])}); " + was)
sys.exit(1 if FAIL else 0)
