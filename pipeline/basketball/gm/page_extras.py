"""page_extras.py: what the GM page shows beside the grades (Adam's walkthrough, Dec 29 2026). Facts and breakdowns, never a new grade.

honors      the season honours on NBA Savant's cards (public/basketball-savant.html), by NBA id
highlights  what a player did for the team after a move: titles, Finals and conference finals, All-Star, All-NBA and MVP seasons
piece_values  what each piece of a trade brought, or would have: they add up to the trade's own grade in hindsight
rosters     who a GM had at midseason, year by year, by how each arrived
books       the team's payroll beside the cap, the tax line and the aprons, each season with every salary on file
roster_style  how old, how new, how homegrown and how expensive his teams were, against the league in the same seasons
draft_mix   the positions and ages he drafted, against everyone picked in the same drafts
"""
import bisect, collections, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
import grade as GR  # noqa: E402
import habits  # noqa: E402
import salary_slots as SAL  # noqa: E402

CARDS = os.path.abspath(os.path.join(HERE, '..', '..', '..', 'public', 'basketball-savant.html'))
PO = json.load(open(os.path.join(HERE, 'out', 'playoff_data.json')))
label = lambda y: f'{y - 1}-{y % 100:02d}'


def read_honors(path=CARDS):
    """{NBA id: {season end year: {'as', 'allnba1', 'mvp', ...}}} from the block NBA Savant bakes into its page."""
    m = re.search(r'AWARDS\s*=\s*(\{.*?\});?\n', open(path, encoding='utf-8').read())
    if not m:
        raise SystemExit("page_extras: the honours block is not in NBA Savant's page any more")
    P = json.loads(m.group(1))['players']
    return {int(p): {int(s[:4]) + 1: set(v) for s, v in by.items()} for p, by in P.items() if str(p).isdigit()}


def check_honors(H, last):
    """Fifteen All-NBA players, one MVP and about two dozen All-Stars in every finished season, or the block is not whole."""
    bad = []
    for y in range(1980, last + 1):
        n = collections.Counter(c for by in H.values() for c in {('allnba' if x.startswith('allnba') else x) for x in by.get(y, ())})
        if n['allnba'] != (15 if y >= 1989 else 10) or n['mvp'] != 1 or not (n['as'] >= 23 or y == 1999):      # no All-Star Game in the 1999 lockout
            bad.append((y, n['allnba'], n['mvp'], n['as']))
    return bad


HONORS = read_honors()
CROWN = {'as': 'All-Star', 'allnba': 'All-NBA', 'mvp': 'MVP', 'fmvp': 'Finals MVP', 'dpoy': 'Defensive Player of the Year', 'roy': 'Rookie of the Year'}
RUN = {}                                       # (team, season) -> 'title', 'finals' or 'conf'
for _y in range(1980, GR.NOW_SEASON + 1):
    for _s in (PO.get(label(_y)) or {}).get('series', []):
        if _s['round'] == 'final':
            RUN[(_s['winner'], _y)], RUN[(_s['loser'], _y)] = 'title', 'finals'
for _y in range(1980, GR.NOW_SEASON + 1):
    for _s in (PO.get(label(_y)) or {}).get('series', []):
        if _s['round'] == 'conf_final':
            RUN.setdefault((_s['loser'], _y), 'conf')


def stay(aid, team, day):
    """(first day, last day) a player spent with the team from a move on `day`; None if it did not bring him."""
    ev = [e for _, _, e in GR.EV.get(aid, [])]
    k = next((i for i, e in enumerate(ev) if e['date'] >= day and e['to'] == team), None)
    if k is None:
        return None
    gone = next((e['date'] for e in ev[k + 1:] if e['from'] == team and e['to'] != team or e['to'] not in (team, *GR.NON_TEAM)), '9999')
    return ev[k]['date'], gone


def highlights(aid, team, day, since=None):
    """[[what, [seasons], first of his career]] a player did with the team after a move. He counts for a season he played for them in:
    a run if he was still there on June 1, an All-Star Game if he was there on February 10, the rest if he was there on April 1."""
    s = since or stay(aid, team, day)
    if not s:
        return []
    vid, pid, out = GR.vid_of(aid), GR.pid_of(aid), collections.defaultdict(list)
    H = HONORS.get(pid, {}) if isinstance(pid, int) else {}
    for y in range(GR.season_of(s[0]), GR.NOW_SEASON + 1):
        if GR.SHARE.get((vid, y), {}).get(team, 0) <= 0:
            continue
        there = lambda md: s[0] < f'{y}-{md}' < s[1]
        if there('06-01') and (team, y) in RUN:
            out[RUN[(team, y)]].append(y)
        for c in H.get(y, ()):
            k = 'allnba' if c.startswith('allnba') else c
            if k in CROWN and there('02-10' if k == 'as' else '04-01'):
                out[k].append(y)
    first = lambda k: min((y for y, cs in H.items() if any(c == k or k == 'allnba' and c.startswith(k) for c in cs)), default=0)
    order = ['title', 'finals', 'conf', 'mvp', 'fmvp', 'dpoy', 'allnba', 'as', 'roy']
    return [[k, sorted(set(out[k]))] + ([1] if k in ('as', 'allnba', 'mvp') and first(k) in out[k] else []) for k in order if out[k]]


def player_of(aid):
    """The player an asset is, or the one a pick became."""
    if aid.startswith('player:'):
        return aid
    b = GR.A.get(aid, {}).get('became')
    return f'player:{b}' if b else None


def piece_values(d):
    """{asset: points in hindsight}, plus for a piece he got and minus for one he sent, as grade.trades() adds them up. None if they do not
    add up to the grade on file (a frozen one), so a list never disagrees with its own total."""
    y0, out = GR.season_of(d['agreed']), {}
    for e in GR.BYTX.get(d['tx'], []):
        a = e['asset']
        if e['kind'] not in ('trade', 'sale') or not (a in d['in'] and e['to'] == d['team'] or a in d['out'] and e['from'] == d['team']):
            continue
        out[a] = out.get(a, 0.0) + (1 if e['to'] == d['team'] else -1) * GR.horizon(GR.held(a, GR.pos_of(a, d['tx'], e['kind'], e['from'], e['to'], e['date'])), y0)
    return {a: round(v, 1) for a, v in out.items()} if d['turned_out'] is not None and abs(sum(out.values()) - d['turned_out']) <= 1 else None


def rosters(dates, held, team, arr, value, name, pid):
    """[{'y', 'date', 'value', 'mix', 'list': [[id, name, value, how he arrived, year]]}], one a season: midseason (February 1), or the last day on file in it."""
    by = {}
    for x in dates:
        y = GR.season_of(x)
        if y not in by or x.endswith('-02-01') or not by[y].endswith('-02-01'):
            by[y] = x
    if dates:
        by[GR.season_of(dates[-1])] = dates[-1] if not by[GR.season_of(dates[-1])].endswith('-02-01') else by[GR.season_of(dates[-1])]
    out = []
    for y, x in sorted(by.items()):
        mix, L = collections.Counter(), []
        for v, a in value(x, team):
            how = habits.arrival(arr, a, team, x) if a.startswith('player:') else None
            mix['picks' if not a.startswith('player:') else (how or ('other',))[0]] += v
            if a.startswith('player:') and len(L) < 12:
                L.append([pid(a), name(a), round(v, 1), (how or ('other', None))[0], int(how[1][:4]) if how else None])
        out.append({'y': y, 'date': x, 'value': round(sum(mix.values()), 1), 'mix': {k: round(v, 1) for k, v in mix.items()}, 'list': L})
    return out


_TH = json.load(open(os.path.join(SAL.DATA, '..', 'cba_thresholds.json')))['seasons'] if SAL.AVAILABLE else {}


def books(team, seasons):
    """[{'season', 'pay', 'cap', 'tax', 'apron1', 'apron2', 'bill'}] for the seasons with every salary on file, from 2005-06."""
    out = []
    num = lambda v: v.get('value') if isinstance(v, dict) else v
    for y in seasons:
        s, t = SAL.season(team, y), _TH.get(label(y)) or {}
        if s.get('payroll') and num(t.get('salary_cap')):
            out.append({'season': label(y), 'pay': s['payroll'], 'cap': num(t['salary_cap']), 'tax': num(t.get('tax_level')), 'apron1': num(t.get('first_apron')), 'apron2': num(t.get('second_apron')), 'bill': s['tax_paid']})
    return out


STYLE = {'age': ('Age of the team', 'years', 'by minutes played'), 'young': ('Minutes to players 22 and under', '%', ''), 'new': ('Minutes to players new to the team', '%', 'not on it the season before'),
         'own': ('Minutes to players he or the team drafted', '%', 'drafted by the team, or got on draft night'), 'pay': ('Payroll', '% of the cap', 'seasons with every salary on file, from 2005-06')}


def team_styles(arr, first=1981):
    """{(team, season): {kind: value}} for every team-season."""
    mins, ages, ids = collections.defaultdict(dict), {}, {}
    for r in GR.ROWS:
        ages[(r['id'], r['y'])] = r.get('age')
        for t, sh in GR.SHARE.get((r['id'], r['y']), {}).items():
            if sh > 0 and r['min']:
                mins[(t, r['y'])][r['id']] = mins[(t, r['y'])].get(r['id'], 0) + sh * r['min']
    for a in GR.A:
        if a.startswith('player:'):
            ids.setdefault(GR.vid_of(a), a)
    out = {}
    for (t, y), m in mins.items():
        tot, old = sum(m.values()), mins.get((t, y - 1))
        aged = {p: v for p, v in m.items() if ages.get((p, y))}
        row = {}
        if aged:
            row['age'] = sum(ages[(p, y)] * v for p, v in aged.items()) / sum(aged.values())
            row['young'] = 100 * sum(v for p, v in aged.items() if ages[(p, y)] <= 22) / sum(aged.values())
        if old and y >= first:
            row['new'] = 100 * sum(v for p, v in m.items() if p not in old) / tot
        how = {p: habits.arrival(arr, ids[p], t, f'{y}-02-01') or habits.arrival(arr, ids[p], t, f'{y}-04-10') or habits.arrival(arr, ids[p], t, f'{y - 1}-11-15') for p in m if p in ids}
        known = {p: h for p, h in how.items() if h}
        if sum(m[p] for p in known) >= 0.8 * tot and y >= 1985:
            row['own'] = 100 * sum(m[p] for p, h in known.items() if h[0] == 'drafted') / sum(m[p] for p in known)
        s = SAL.season(t, y)
        cap = (_TH.get(label(y)) or {}).get('salary_cap')
        cap = cap.get('value') if isinstance(cap, dict) else cap
        if s.get('payroll') and cap:
            row['pay'] = 100 * s['payroll'] / cap
        out[(t, y)] = row
    return out


def roster_style(jobs, T, least=habits.MIN_SHARE):
    """jobs: {key: (team, {season: his share})}, finished seasons. -> {key: {kind: {'v', 'league', 'pct', 'n'}}}: his seasons' average, the league's in
    the same seasons, and where the gap falls among every job with two or more such seasons."""
    lg = {}
    for k in STYLE:
        by = collections.defaultdict(list)
        for (t, y), row in T.items():
            if k in row:
                by[y].append(row[k])
        lg[k] = {y: sum(v) / len(v) for y, v in by.items()}
    out, gaps = collections.defaultdict(dict), collections.defaultdict(dict)
    for key, (t, sh) in jobs.items():
        for k in STYLE:
            ys = [(y, w) for y, w in sh.items() if k in T.get((t, y), {}) and w > 0]
            n = sum(w for _, w in ys)
            if n < least:
                continue
            v, m = sum(w * T[(t, y)][k] for y, w in ys) / n, sum(w * lg[k][y] for y, w in ys) / n
            out[key][k] = {'v': round(v, 1), 'league': round(m, 1), 'n': round(n, 1)}
            gaps[k][key] = round(v - m, 6)
    for k, g in gaps.items():
        xs = sorted(g.values())
        for key, v in g.items():
            out[key][k]['pct'] = round(100 * bisect.bisect_left(xs, v) / max(1, len(xs) - 1))
    return dict(out)


AGES = ['19 or under', '20', '21', '22', '23 or over']
_first = {}
for _r in GR.ROWS:
    if _r['id'] not in _first or _r['y'] < _first[_r['id']]['y']:
        _first[_r['id']] = _r


_min = collections.defaultdict(collections.Counter)
for _r in GR.ROWS:
    _min[_r['id']][_r['pos']] += _r['min'] or 0


def drafted_as(pid, year):
    """{'pos', 'age'} of a pick: the position he has played most, and his age in his would-be rookie season."""
    r = _first.get(pid)
    if not r or not year:
        return {}
    a = r['age'] - (r['y'] - year - 1) if r.get('age') else None
    return {'pos': max(sorted(_min[pid]), key=lambda k: _min[pid][k]), **({'age': int(a)} if a and 17 <= a <= 27 else {})}


def draft_classes(decisions):
    """{(team, year): [wins value over slot, place among the teams that drafted that year, of, place among every class, of]}: what each team's picks
    of one draft came to together, in hindsight, against what their slots usually bring. Only drafts where every pick can be judged."""
    by, open_ = collections.defaultdict(list), set()
    for d in decisions:
        if d['type'] == 'draft':
            y = int(d['date'][:4])
            if d['turned_out'] is None:
                open_.add(y)
            else:
                by[(d['team'], y)].append(d['turned_out'])
    tot = {k: sum(v) for k, v in by.items() if k[1] not in open_}
    place = lambda k, L: 1 + sum(v > tot[k] for v in L)
    years = collections.defaultdict(list)
    for (_, y), v in tot.items():
        years[y].append(v)
    return {k: [round(v, 1), place(k, years[k[1]]), len(years[k[1]]), place(k, tot.values()), len(tot)] for k, v in tot.items()}


def age_group(a):
    return AGES[max(0, min(4, int(a) - 19))]


def draft_mix(picks, everyone):
    """picks: [(year, {'pos', 'age'})] he made; everyone: {year: the same for every pick of that draft}.
    -> {'pos': [[group, his share, the league's]], 'age': [...], 'n'}: the league's is each draft's, weighted by how many of his picks were in it."""
    out = {}
    for k, G, of in (('pos', ('Guard', 'Wing', 'Forward', 'Center'), lambda x: x.get('pos')), ('age', AGES, lambda x: age_group(x['age']) if x.get('age') else None)):
        mine = [(y, of(x)) for y, x in picks if of(x) in G]
        if len(mine) < 5:
            continue
        n, lg = collections.Counter(g for _, g in mine), collections.Counter()
        for y, c in collections.Counter(y for y, _ in mine).items():
            L = [of(x) for x in everyone.get(y, ()) if of(x) in G]
            for g in L:
                lg[g] += c / len(L)
        out[k] = [[g, round(n[g] / len(mine), 3), round(lg[g] / sum(lg.values()), 3)] for g in G]
        out['n'] = max(out.get('n', 0), len(mine))
    return out or None
