"""build_history.py — Module 3: every season salary back to 1984-85, team-season payrolls, years of control.

Sources: BR team-season salary tables (fetch_history.py br), Patricia Bender's season files (cached), ESPN's
per-season contract records (fetch_history.py espn), and Module 2's 2026-27 data. Facts and links only.

Rows: one per player, season and team. A player traded mid-season gets a row per team when a source splits
his salary (different amounts on each team page); when every source gives the same full figure on each team,
one row is kept and marked full_season (attributed to the team ESPN names, else the last team).

Independence (Module 0): BR is Bender's figure before 2016-17, so it never counts as a second source then;
ESPN and Bender are the independent pair to 2015-16, ESPN and BR from 2016-17. Tags and markers follow
Adam's rules (build_contracts.tag). A season no source covers is 'not available'; nothing is estimated.

    python3 build_history.py     -> data/salaries_history.json, data/team_payroll_history.json,
                                    data/years_of_control.json.gz, out/module3_report.txt
"""
import gzip
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('GM_CACHE', os.path.expanduser('~/Basketball-Savant/cache_contracts'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'research', 'contract-tab', 'module0'))
from diskguard import guard  # noqa: E402
import bender  # noqa: E402
import test40  # noqa: E402
import br_crosswalk  # noqa: E402
from cba_engine import Engine  # noqa: E402

GM = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out'
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
DATA = os.path.join(HERE, 'data')
E = Engine()
NICK = {'Hawks': 'ATL', 'Celtics': 'BOS', 'Celtis': 'BOS', 'Nets': 'BKN', 'Bobcats': 'CHA', 'Bulls': 'CHI', 'Cavaliers': 'CLE',
        'Mavericks': 'DAL', 'Nuggets': 'DEN', 'Pistons': 'DET', 'Warriors': 'GSW', 'Rockets': 'HOU', 'Pacers': 'IND',
        'Clippers': 'LAC', 'Lakers': 'LAL', 'Grizzlies': 'MEM', 'Heat': 'MIA', 'Bucks': 'MIL', 'Timberwolves': 'MIN',
        'Pelicans': 'NOP', 'Knicks': 'NYK', 'Thunder': 'OKC', 'Sonics': 'OKC', 'SuperSonics': 'OKC', 'Supersonics': 'OKC',
        'Magic': 'ORL', '76ers': 'PHI', 'Suns': 'PHX', 'Blazers': 'POR', 'Trailblazers': 'POR', 'Kings': 'SAC', 'Spurs': 'SAS',
        'Raptors': 'TOR', 'Jazz': 'UTA', 'Bullets': 'WAS', 'Wizards': 'WAS'}
ESPN = {'1': 'ATL', '2': 'BOS', '17': 'BKN', '30': 'CHA', '4': 'CHI', '5': 'CLE', '6': 'DAL', '7': 'DEN', '8': 'DET', '9': 'GSW',
        '10': 'HOU', '11': 'IND', '12': 'LAC', '13': 'LAL', '29': 'MEM', '14': 'MIA', '15': 'MIL', '16': 'MIN', '3': 'NOP',
        '18': 'NYK', '25': 'OKC', '19': 'ORL', '20': 'PHI', '21': 'PHX', '22': 'POR', '23': 'SAC', '24': 'SAS', '28': 'TOR',
        '26': 'UTA', '27': 'WAS'}
PARTIAL = {'1984-85', '1985-86', '1986-87', '1987-88', '1989-90', '1994-95'}   # BR stars-only / partial lists


def franchise_br(code):
    return {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}.get(code, br_crosswalk.TEAM_MAP.get(code, (code,))[0])


def franchise_bender(name, season):
    nick = name.split()[-1]
    if nick == 'Hornets':                       # Charlotte 1988-2002 (Savant files it as CHA), New Orleans 2002-13
        return 'NOP' if name.startswith('New Orleans') else 'CHA'
    return NICK.get(nick)


def franchise_espn(tid, season):
    t = ESPN.get(tid)
    if t == 'NOP' and season < '2002-03':       # ESPN keeps the 1988-2002 Hornets on New Orleans' id
        return 'CHA'
    return t


def season_label(end):
    return f'{end - 1}-{str(end)[2:]}'


def main():
    guard('build_history.py')
    br = json.load(open(os.path.join(HERE, 'out', 'history_br.json')))
    es = json.load(open(os.path.join(HERE, 'out', 'history_espn.json'))) if os.path.exists(os.path.join(HERE, 'out', 'history_espn.json')) else {'ids': {}, 'seasons': {}}
    # player-season-team universe: BR totals (who actually played), 1979-80 on
    roster = defaultdict(set)              # (season, franchise) -> {brid}
    names, played = {}, defaultdict(set)   # brid -> name; brid -> {(season, franchise)}
    for y in range(1980, 2027):
        for brid, tm, mins, name in json.load(gzip.open(f'{GM}/facts/totals_{y}.json.gz')):
            if tm in ('TOT', '2TM', '3TM', '4TM'):
                continue
            f = franchise_br(tm)
            roster[(season_label(y), f)].add(brid)
            names.setdefault(brid, name)
            played[brid].add((season_label(y), f))
    # sources -> rows[(brid, season)][franchise] = {src: amount}
    rows = defaultdict(lambda: defaultdict(dict))
    urls = {}
    for key, v in br.items():
        code, y = key.rsplit('-', 1)
        s, f = season_label(int(y)), franchise_br(code)
        for brid, name, amt in v.get('rows', []):
            if brid:
                rows[(brid, s)][f]['br'] = rows[(brid, s)][f].get('br', 0) + amt
                urls[('br', s, f)] = v['url']
                names.setdefault(brid, name)
    by_name = defaultdict(list)            # season -> norm name -> [brid]
    for brid, nm in names.items():
        by_name[test40.norm(nm)].append(brid)
    for fcode in bender.FILES:
        s = bender.season(fcode)
        for nm, rs in bender.parse(fcode, test40.norm).items():
            for r in rs:
                f = franchise_bender(r['team'], s)
                cands = [b for b in by_name.get(nm, []) if (s, f) in played[b] or (b, s) in rows]
                if not cands:                     # waived (dead money) or injured all season: not in that box score
                    y = int(s[:4]) + 1
                    cands = [b for b in by_name.get(nm, []) if any(abs(int(ss[:4]) + 1 - y) <= 3 for ss, _ in played[b])]
                if not cands:                     # never played: keep the salary under his name (no Savant player-season)
                    cands = [f'name:{nm}']
                    names.setdefault(cands[0], r.get('name') or nm)
                if len(cands) == 1:
                    if 'amnest' in r['note'].lower() and 'dnc' in r['note'].lower():
                        rows[(cands[0], s)][f]['amnesty'] = True     # paid, but excluded from Team Salary (2011 CBA)
                    rows[(cands[0], s)][f]['bender'] = rows[(cands[0], s)][f].get('bender', 0) + r['salary']
                    if r.get('paid'):
                        rows[(cands[0], s)][f]['bender_paid'] = r['paid']
                    urls[('bender', s)] = r['url']
    # ESPN's historical records name the player's LAST team (every Shaquille O'Neal season says BOS), so an ESPN
    # figure is placed by season: on the only team row the other sources have, on the row it matches, else on the
    # team he played for (one team) or marked full-season on the last team he played for.
    last_team = {}
    for y in range(1980, 2027):
        for brid, tm, *_ in json.load(gzip.open(f'{GM}/facts/totals_{y}.json.gz')):
            if tm not in ('TOT', '2TM', '3TM', '4TM'):
                last_team[(brid, season_label(y))] = franchise_br(tm)
    for brid, x in es['ids'].items():
        best = x.get('chosen')
        if not best:
            years = {int(ss[:4]) + 1 for ss, _ in played[brid]}
            best = max(x['candidates'][:3], key=lambda a: len({int(k[:4]) + 1 for k in es['seasons'].get(a, {})} & years), default=None)
        for s, (sal, tid, inc, minexc) in (es['seasons'].get(best) or {}).items():
            if not sal:
                continue
            have = rows.get((brid, s)) or {}
            match = [f for f, t in have.items() if any(abs(sal - (t.get(k) or -1e12)) <= 1000 for k in ('bender', 'br'))]
            if len(have) == 1:
                f, full = next(iter(have)), False
            elif match:
                f, full = match[0], False
            else:
                teams_played = {ff for ss, ff in played[brid] if ss == s}
                f = next(iter(teams_played)) if len(teams_played) == 1 else last_team.get((brid, s))
                full = len(teams_played) > 1
            if not f:
                continue
            rows[(brid, s)][f]['espn'] = sal
            rows[(brid, s)][f]['espn_id'] = best
            if full:
                rows[(brid, s)][f]['espn_full_season'] = True
    for (b, s), teams in rows.items():
        k = 'bender' if s < '2016-17' else 'br'
        tot = sum(t.get(k) or 0 for t in teams.values())
        if tot:
            SECOND[(b, s)] = tot
    # Module 2 (2026-27) joins as-is
    cur = json.load(open(os.path.join(DATA, 'contracts_current.json')))['contracts']
    # ---- tag every row ----
    out, report_c = [], Counter()
    for (brid, s), teams in rows.items():
        if s > '2025-26':
            continue
        nteams = len(teams)
        same_br = nteams > 1 and len({t.get('br') for t in teams.values() if t.get('br')}) == 1
        for f, v in teams.items():
            espn, brv, bnd = v.get('espn'), v.get('br'), v.get('bender')
            pre = s < '2016-17'
            a, b = (espn, bnd) if pre else (espn, brv)
            second_label = 'Bender' if pre else 'Basketball-Reference'
            tag, chosen, marker, det = verify(a, b, brv if pre else None, s, brid, teams, v)
            r = {'player': names.get(brid), 'br_id': brid, 'season': s, 'team': f,
                 'cap_hit': chosen, 'verification': tag, 'marker': marker, 'partial_list': s in PARTIAL and not espn,
                 'full_season': bool(same_br or v.get('espn_full_season')), 'sources': [x for x in (
                     {'source': 'ESPN', 'value': espn, 'url': f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{v['espn_id']}/contracts/{int(s[:4]) + 1}"} if espn else None,
                     {'source': 'Patricia Bender', 'value': bnd, 'url': urls.get(('bender', s))} if bnd else None,
                     {'source': 'Basketball-Reference', 'value': brv, 'url': urls.get(('br', s, f)),
                      'independent': not pre} if brv else None) if x],
                 'detail': det}
            if v.get('amnesty'):
                r['amnesty'] = True
                r['cash'] = chosen
                r['detail']['amnesty'] = 'amnestied: paid, not counted in Team Salary (2011 CBA Art. VII s.12(f)(5))'
            if v.get('bender_paid'):
                r['cash'] = v['bender_paid']
                r['detail']['lockout'] = 'Bender\'s paid figure (lockout season) kept as cash'
            out.append(r)
            report_c[(s, tag)] += 1
    nba_ids(out, cur)
    json.dump({'built': 'build_history.py', 'rows': out}, open(os.path.join(DATA, 'salaries_history.json'), 'w'))
    coverage = coverage_report(out, played)
    teams = team_seasons(out, roster)
    control = years_of_control(out)
    write_report(report_c, coverage, teams, control)


def verify(a, b, br_checker, s, brid, teams, v):
    """a = ESPN (cap hit), b = the independent second source for the era. -> tag, figure, marker, detail."""
    det = {}
    rules = rule_values(s, brid, [x for x in (a, b, br_checker, v.get('br')) if x])
    hit = lambda x: [k for k, val in rules.items() if val == x]
    if a and b:
        if abs(a - b) <= 1000:
            return 'two_source', a, None, {'rule_match': hit(a) or None}
        for k in (-1, 1):                       # wrong-year filing: ESPN's figure is the other source's next/previous season
            s2 = f'{int(s[:4]) + k}-{str(int(s[:4]) + k + 1)[2:]}'
            o = SECOND.get((brid, s2))
            if o and abs(a - o) <= 1000:
                return ('rule_confirmed' if hit(b) else 'reported'), b, None, {'espn_error': f'wrong year (ESPN {s} = {s2} elsewhere)', 'one_source': True}
        mins = {val for k, val in rules.items() if k.startswith('minimum (')}
        two = rules.get('minimum cap hit (two years of service)')
        if a == two and b in mins:
            return 'rule_confirmed', a, None, {'measures': 'ESPN cap hit, other source cash (one-year minimum)', 'cash': b}
        gap = abs(a - b) / max(a, b)
        pick = b if (hit(b) and not hit(a)) else a
        return 'disputed', pick, 'quiet' if gap < 0.15 else 'flag', {'gap': round(gap, 4), 'values': [a, b]}
    one = a or b or br_checker or v.get('br')
    if one is None:
        return 'not_available', None, None, {}
    if hit(one):
        return 'rule_confirmed', one, None, {'rule_match': hit(one)}
    return 'reported', one, None, {'one_source': True}


SECOND = {}     # (brid, season) -> the era's second source (Bender to 2015-16, BR after), summed over teams


_PICKS = None


def rule_values(s, brid, seen):
    """CBA values to the dollar for this player-season (rookie scale, minimums, cap hit, exceptions, maximum)."""
    global _PICKS
    if _PICKS is None:
        _PICKS = {}
        for a in json.load(open(os.path.join(GM, 'ledger_assets.json'))).values():
            if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became') and a['year'] >= 1995:
                _PICKS[a['became']] = (a['year'], a['overall'])
    out = {}
    row = TH.get(s, {})
    ms = row.get('minimum_scale', {})
    for yos, v in (ms.get('yos') or {}).items():
        out[f'minimum ({yos} years of service)'] = v
    for start_k in range(5):                     # later years of multi-year minimum deals
        s0 = f'{int(s[:4]) - start_k}-{str(int(s[:4]) - start_k + 1)[2:]}'
        cy = TH.get(s0, {}).get('minimum_scale', {}).get('contract_years') or {}
        for yos, cols in cy.items():
            if start_k < len(cols):
                out.setdefault(f'minimum ({yos} years, contract year {start_k + 1}, {s0} scale)', cols[start_k])
    if (ms.get('yos') or {}).get('2') and s >= '1999-00':
        out['minimum cap hit (two years of service)'] = ms['yos']['2']
    if brid in _PICKS:
        dy, pick = _PICKS[brid]
        first = f'{dy}-{str(dy + 1)[2:]}'
        k = int(s[:4]) - dy
        rs = TH.get(first, {}).get('rookie_scale', {}).get('picks', {}).get(str(pick))
        if rs and 0 <= k <= 2:
            for pct in (0.8, 1.0, 1.2):
                out[f'rookie scale {int(pct * 100)}% (pick {pick}, year {k + 1})'] = int(round(rs[k] * pct))
    for f, lab in (('mle', 'mid-level'), ('mle_non_taxpayer', 'non-taxpayer mid-level'), ('mle_taxpayer', 'taxpayer mid-level'),
                   ('mle_room', 'room mid-level'), ('bae', 'bi-annual')):
        x = (row.get(f) or {}).get('value')
        if x:
            out[f'{lab}, full amount'] = x
    mx = (row.get('max_salary') or {}).get('value')
    if isinstance(mx, dict):
        for k, x in mx.items():
            out[f'maximum ({k} years)'] = x
    # Exceptions and maxima count only when known to the dollar and not a round $100,000: the NBA published the
    # pre-2007 mid-levels to $0.1 million, and a $1,000,000 or $9,000,000 salary is as likely negotiated as an
    # exception (the 1995-97 "$1 Million Exception").
    for k in [k for k in out if k.startswith(('mid-level', 'non-taxpayer', 'taxpayer', 'room', 'bi-annual', 'maximum'))]:
        if out[k] % 100_000 == 0:
            del out[k]
    kind = (((row.get('mle') or {}).get('source')) or {}).get('kind', '')
    if kind.endswith('(to $0.1 million)') or 'history list' in kind:
        out.pop('mid-level, full amount', None)
    return out


def nba_ids(rows, cur):
    idx = {}
    for r in rows:
        b = r['br_id']
        if b not in idx:
            c = br_crosswalk.canonical_id(b, r['player'] or '')
            idx[b] = c if isinstance(c, int) else None
        r['nba_id'] = idx[b]


def coverage_report(rows, played):
    """Per season: Savant player-seasons (BR totals, who played) with a salary, without, and salaries with no
    player-season (dead money, players who never appeared)."""
    have = {(r['br_id'], r['season'], r['team']) for r in rows if r['cap_hit']}
    have_ps = {(b, s) for b, s, _ in have}
    out = {}
    for y in range(1980, 2027):
        s = season_label(y)
        ps = {(b, s) for b, xs in played.items() for (ss, f) in xs if ss == s}
        sal = {(b, ss) for b, ss in have_ps if ss == s}
        out[s] = {'player_seasons': len(ps), 'with_salary': len(ps & sal), 'without': len(ps - sal), 'salaries_without_player_season': len(sal - ps)}
    return out


def team_seasons(rows, roster):
    by = defaultdict(list)
    for r in rows:
        by[(r['season'], r['team'])].append(r)
    out = {}
    over_tax = defaultdict(dict)
    for (s, f) in sorted(by, key=lambda x: x[0]):
        rs = by[(s, f)]
        ts = sum(r['cap_hit'] or 0 for r in rs if not r.get('amnesty'))
        listed = {r['br_id'] for r in rs if r['cap_hit']}
        rost = roster.get((s, f), set())
        ver = sum(1 for r in rs if r['verification'] in ('two_source', 'rule_confirmed'))
        share = len(listed & rost) / len(rost) if rost else 0
        status = 'complete' if share >= 0.999 else 'partial'
        line = E.team_line(s, ts) if TH[s]['salary_cap']['value'] else None
        prior = [over_tax[f].get(f'{int(s[:4]) - k}-{str(int(s[:4]) - k + 1)[2:]}', False) for k in range(4, 0, -1)]
        tax = E.luxury_tax(s, ts, prior) if TH[s]['tax_level'].get('status') != 'did_not_exist' else None
        tl = TH[s]['tax_level'].get('value')
        over_tax[f][s] = bool(tl and ts > tl)
        out[f'{s}|{f}'] = {'season': s, 'team': f, 'team_salary': ts, 'players_with_salary': len(listed),
                           'roster': len(rost), 'roster_share_with_salary': round(share, 3), 'verified_rows': ver,
                           'coverage': status, 'line': line.value if line else None,
                           'tax_owed': tax.value if tax else None, 'tax_rules': tax.rules if tax else None,
                           'dead_money_rows': sum(1 for r in rs if r['br_id'] not in rost),
                           'note': 'Team Salary as the sum of season salaries on file (cap hits where ESPN has them); partial seasons understate it'}
    json.dump({'teams': out}, open(os.path.join(DATA, 'team_payroll_history.json'), 'w'))
    return out


def years_of_control(rows):
    """For every ledger event (player, team, date): seasons left with salary on that team from that season on."""
    sal = defaultdict(set)
    for r in rows:
        if r['cap_hit']:
            sal[(r['br_id'], r['team'])].add(r['season'])
    ev = json.load(open(os.path.join(GM, 'ledger_events.json')))
    out = []
    for e in ev:
        if not e['asset'].startswith('player:') or e['to'] in ('POOL', 'DRAFT', 'RETIRED'):
            continue
        b, f, d = e['asset'][7:], franchise_br(e['to']), e['date']
        y = int(d[:4]) if int(d[5:7]) >= 7 else int(d[:4]) - 1
        s = f'{y}-{str(y + 1)[2:]}'
        left, k = 0, 0
        while f'{y + k}-{str(y + k + 1)[2:]}' in sal[(b, f)]:
            left += 1
            k += 1
        out.append([b, f, d, s, left])
    with gzip.open(os.path.join(DATA, 'years_of_control.json.gz'), 'wt') as fh:
        json.dump({'columns': ['br_id', 'team', 'date', 'season', 'seasons_left_with_salary'],
                   'note': 'Seasons left = consecutive seasons from the event\'s season with a salary on file for that team. '
                           'Options are marked only for current contracts (Module 2); before then they are not known.',
                   'rows': out}, fh)
    return out


def write_report(c, coverage, teams, control):
    lines = ['tags by season:']
    for s in sorted({s for s, _ in c}):
        lines.append(f'  {s} ' + ', '.join(f'{t} {c[(s, t)]}' for t in ('two_source', 'rule_confirmed', 'reported', 'disputed', 'not_available') if c[(s, t)]))
    lines.append('coverage (Savant player-seasons with salary / without / salaries with no player-season):')
    for s, v in coverage.items():
        lines.append(f"  {s} {v['with_salary']}/{v['player_seasons']} without {v['without']} extra {v['salaries_without_player_season']}")
    cc = Counter(v['coverage'] for v in teams.values())
    lines.append(f'team-seasons: {len(teams)} {dict(cc)}')
    lines.append(f'years-of-control rows: {len(control)}')
    open(os.path.join(HERE, 'out', 'module3_report.txt'), 'w').write('\n'.join(lines))
    print('\n'.join(lines[:6] + lines[-3:]))


if __name__ == '__main__':
    main()
