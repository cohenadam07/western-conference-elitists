"""find_ids.py — who a salary row belongs to, where a unique spelling of his name did not say (B426).

br_crosswalk.canonical_id links a player only when the NBA's player list has his name once and spells it the same way, so
Jimmy Butler ("Jimmy Butler III" there), J.R. Smith and both Marcus Morrises' salaries stood in the history with no NBA id,
and salaries filed under a misspelled name ("mugssy bogues") with no player at all. Two answers, both from the seasons
themselves, never from a name alone:

  ids    {Basketball-Reference id: NBA id}: GM Savant's resolver (grade.nba_id), kept only where the NBA id played a season
         this Basketball-Reference id played, and where no other player's rows hold that id already;
  names  {"name:<as filed>": Basketball-Reference id}: the one player on that team that season (the season totals) who has no
         salary there and whose name is close to the one filed, in every season filed. Two candidates, or none: left alone.

    GM_DIR=<gm folder with its out/> python3 find_ids.py      -> player_ids.json, and prints what it matched
build_history.py reads player_ids.json; apply() puts it on a salary history already built."""
import collections
import difflib
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
HIST, OUT = os.path.join(HERE, 'data', 'salaries_history.json'), os.path.join(HERE, 'player_ids.json')
TEAM = {'BKN': ('BRK', 'NJN'), 'CHA': ('CHO', 'CHA', 'CHH'), 'PHX': ('PHO',), 'NOP': ('NOP', 'NOH'), 'WAS': ('WAS', 'WSB'),
        'OKC': ('OKC', 'SEA'), 'MEM': ('MEM', 'VAN'), 'SAC': ('SAC', 'KCK')}
# names filed that share no spelling with the player's own
ALSO = {'akeem olajuwon': 'hakeem olajuwon', 'chris jackson': 'mahmoud abdul-rauf', 'olivier saint-jean': 'tariq abdul-wahad',
        'brian williams': 'bison dele', 'tyrone bogues': 'muggsy bogues', 'anthony webb': 'spud webb', 'glen rivers': 'doc rivers',
        'eric floyd': 'sleepy floyd', 'vernell coles': 'bimbo coles', 'theodore edwards': 'blue edwards', 'charles outlaw': 'bo outlaw',
        'nene hilario': 'nene', 'ron artest': 'metta world peace', 'predrag stojakovic': 'peja stojakovic',
        'emanuel ginobili': 'manu ginobili', 'maurice williams': 'mo williams', 'wes matthews': 'wesley matthews',
        'bj mullens': 'byron mullens', 'louis amundson': 'lou amundson', 'patrick mills': 'patty mills', 'jeff pendergraph': 'jeff ayres',
        'jordan farmer': 'jordan farmar', 'jeffrey taylor': 'jeff taylor', 'sasha kravtsov': 'viacheslav kravtsov',
        'sasha kravtosov': 'viacheslav kravtsov', 'jin ha seung': 'ha seung-jin', 'dointe christmas': 'dionte christmas'}


def norm(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', (s or '').lower()) if unicodedata.category(c) != 'Mn')
    w = [x for x in s.replace('.', '').replace("'", '').replace('-', ' ').split() if x not in ('jr', 'sr', 'ii', 'iii', 'iv')]
    return ' '.join(w)


def close(a, b):
    """The same name but for a slip: the surnames nearly equal, and the first names nearly equal or one short for the other."""
    a, b = norm(a).split(), norm(b).split()
    if not a or not b:
        return False
    r = lambda x, y: difflib.SequenceMatcher(None, x, y).ratio()  # noqa: E731
    f, g = a[0], b[0]
    return r(a[-1], b[-1]) >= 0.78 and (f[:3] == g[:3] or r(f, g) >= 0.7 or (len(f) <= 2 and f[0] == g[0])) or r(' '.join(a), ' '.join(b)) >= 0.88


def main():
    gm = os.environ.get('GM_DIR') or os.path.join(HERE, '..', 'gm')
    sys.path[:0] = [gm, os.path.join(gm, '..')]
    here = os.getcwd()
    os.chdir(gm)
    import grade as GR
    os.chdir(here)
    rows = json.load(open(HIST))['rows']
    held = collections.defaultdict(set)
    paid = {(r['br_id'], r['season'], r['team']) for r in rows}
    lost, filed = {}, collections.defaultdict(list)
    for r in rows:
        if (r['br_id'], None) in HAND:
            continue
        if str(r['br_id']).startswith('name:'):
            if not r.get('nba_id'):
                filed[r['br_id']].append(r)
        elif r.get('nba_id'):
            held[r['nba_id']].add(r['br_id'])
        else:
            lost[r['br_id']] = r['player']
    ids = {}
    for b, n in sorted(lost.items()):
        i = GR.nba_id(b, GR.BR_NAME.get(b, ''), n)
        if isinstance(i, int) and not held.get(i) and GR.NBA_YEARS.get(i, set()) & GR.BR_YEARS.get(b, set()):
            ids[b] = i
    roster = collections.defaultdict(set)
    for (b, y), sh in GR._SHARE_BR.items():
        for t in sh:
            roster[(t, y)].add(b)
    names, why = {}, {}
    for key, rs in sorted(filed.items()):
        n = key[5:]
        got = []
        for r in rs:
            y = int(r['season'][:4]) + 1
            on = {b for t in TEAM.get(r['team'], (r['team'],)) for b in roster.get((t, y), ()) if (b, r['season'], r['team']) not in paid}
            want = ALSO.get(n)
            got.append({b for b in on if (norm(GR.BR_NAME[b]) == norm(want) if want else close(n, GR.BR_NAME[b]))})
        hit = [g for g in got if g]                          # a season he did not play has no line in the totals
        if hit and all(len(g) == 1 for g in hit) and len(set.union(*hit)) == 1:
            names[key] = next(iter(hit[0]))
            why[key] = GR.BR_NAME[names[key]]
    for b in {*names.values(), *HAND.values()}:             # a man found by name may need his NBA id too
        i = GR._nba_id_any(b)
        if isinstance(i, int) and not (held.get(i, set()) - {b}) and b not in ids and b not in held.get(i, ()):
            ids[b] = i
    json.dump({'about': 'find_ids.py', 'ids': dict(sorted(ids.items())), 'names': dict(sorted(names.items()))}, open(OUT, 'w'), indent=1)
    print(len(ids), 'Basketball-Reference ids linked;', len(names), 'of', len(filed), 'filed names found')
    print(why)
    print('left:', sorted(k[5:] for k in filed if k not in names))


# One row too many: Wesley Matthews spent 2009-10 with Utah and joined Portland in July 2010; ESPN has a second 2003-04 figure for
# Ron Artest in Indiana, and the other one ($5,473,684) is his next season's ($6,157,895) less its 12.5% raise.
NOT_HIS = {('matthwe02', '2009-10', 'POR', 457_588), ('artesro01', '2003-04', 'IND', 2_676_000),
           ('jetereu01', '2010-11', 'DET', 473_604), ('name:eugene jeter', '2010-11', 'DET', 473_604)}           # Pooh Jeter's one season was Sacramento's

# Told by hand, where the season totals cannot (paid without playing, or a nickname): his seasons before and after carry on the pay.
HAND = {('name:ron artest', None): 'artesro01', ('name:pooh jeter', None): 'jetereu01', ('name:predrag danilovic', None): 'danilsa01', ('name:aleksandar pavlovic', None): 'pavloal01',
        ('name:anthonio daniels', None): 'daniean01', ('name:kevin gamle', None): 'gamblke01', ('name:don mclean', None): 'macledo01',
        ('name:scott pollard', None): 'pollasc01', ('name:vassillis spanoulis', None): 'spanova01', ('name:tariq abdul-wahad', None): 'abdulta01',
        ('name:elliott perry', None): 'perryel01', ('name:alek radojevic', None): 'radojal01', ('name:michael sweetney', None): 'sweetmi01',
        ('name:curtis borchard', None): 'borchcu01', ('name:ibrahim kutluay', None): 'kutluib01', ('name:vitor faverani', None): 'favervi01',
        ('name:miroslav radujica', None): 'radulmi01',
        # Hot Rod Williams (Cleveland, Phoenix, Dallas) under the other John Williams (Washington, the Clippers)
        ('willijo02', '1993-94', 'CLE'): 'williho01', ('willijo02', '1995-96', 'PHX'): 'williho01', ('willijo02', '1996-97', 'PHX'): 'williho01',
        ('willijo02', '1997-98', 'PHX'): 'williho01', ('name:john williams', '1998-99', 'DAL'): 'williho01'}


def rename(rows, names):
    """Rows filed under a misspelled name, or under a namesake, go to the player, unless he already has a row for that team and
    season; the rows of NOT_HIS are dropped."""
    rows[:] = [r for r in rows if (r['br_id'], r['season'], r['team'], r['cap_hit']) not in NOT_HIS]
    have = {(r['br_id'], r['season'], r['team']) for r in rows}
    n = 0
    for r in rows:
        k = r['br_id']
        b = HAND.get((k, r['season'], r['team'])) or HAND.get((k, None)) or names.get(k)
        if b and (b, r['season'], r['team']) not in have:
            r['br_id'], r['nba_id'] = b, None
            have.add((b, r['season'], r['team']))
            n += 1
    return n


def apply():
    """player_ids.json onto the salary history on file; nothing else in a row changes."""
    d, m = json.load(open(HIST)), json.load(open(OUT))
    known = {r['br_id']: r['nba_id'] for r in d['rows'] if r.get('nba_id')}
    n = rename(d['rows'], m['names'])
    k = 0
    for r in d['rows']:
        i = known.get(r['br_id']) or m['ids'].get(r['br_id'])
        if not r.get('nba_id') and i:
            r['nba_id'] = i
            k += 1
    json.dump(d, open(HIST, 'w'))
    print(n, 'rows renamed,', k, 'rows given an NBA id,', sum(not r.get('nba_id') for r in d['rows']), 'left without one')


if __name__ == '__main__':
    apply() if sys.argv[1:] == ['apply'] else main()
