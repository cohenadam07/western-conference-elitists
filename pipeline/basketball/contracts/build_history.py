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
import season_end  # noqa: E402
from cba_engine import Engine  # noqa: E402

import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM = gm_path.out()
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
# Salaries excluded from Team Salary under the career-ending injury or illness provision (rule career_ending_2017):
# granted case by case, so each is listed with its source. Paid, shown, not counted.
CAREER_ENDING = {
    ('boshch01', 'MIA'): {'seasons': ('2017-18', '2018-19'), 'rule': 'career_ending_2017',
                          'source': 'https://www.hoopsrumors.com/2017/07/heat-officially-waive-chris-bosh.html',
                          'fact': 'Heat waived Bosh after a medical review ruled his illness career-ending; his salary no longer counts against their cap'},
}
# Waived players whose contract was only partly guaranteed: the guaranteed part is what stays on the books (dead
# money). Bender lists the full salary. Sourced case by case.
PARTIAL_GUARANTEE = {
    ('cartevi01', 'PHX', '2011-12'): {'counted': 4_000_000, 'source': 'https://www.nbcsports.com/nba/news/suns-now-have-more-time-to-decide-on-vince-carters-contract',
                                      'also': 'https://www.nba.com/suns/news/carter_waived_111209.html',
                                      'fact': 'waived Dec 9, 2011; $4 million of his final-year salary was guaranteed'},
}
# A figure that covers only part of a player's season, found by hand and not resolvable from the sources.
PARTIAL_FIGURE = {
    ('buckngr01', 'DAL', '1999-00'): {'reference': "Adam's audit, Nov 25 2026 (news reports)",
                                      'fact': "two 10-day contracts (Jan 6 and Jan 16, 2000), then a guaranteed minimum for the rest of the season (Jan 26); Bender's $47,647 is too low for all three and her 1999-00 file carries no roster date"},
}
TEAM_AT = json.load(open(os.path.join(HERE, 'data', 'team_names_by_season.json')))['teams']
HAND = json.load(open(os.path.join(HERE, 'data', 'hand_checks.json')))['seasons']
PARTIAL = {'1984-85', '1985-86', '1986-87', '1987-88', '1989-90', '1994-95'}   # BR stars-only / partial lists


def franchise_br(code):
    # NOH / NOK (New Orleans 2002-13, New Orleans/Oklahoma City 2005-07) are the Pelicans' franchise
    return {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX', 'NOH': 'NOP', 'NOK': 'NOP'}.get(code, br_crosswalk.TEAM_MAP.get(code, (code,))[0])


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


def rosters():
    """BR totals, who actually played (1979-80 on): ({(season, franchise): {brid}}, {brid: name},
    {brid: {(season, franchise)}}, {(brid, season, franchise): minutes})."""
    roster = defaultdict(set)              # (season, franchise) -> {brid}
    names, played = {}, defaultdict(set)   # brid -> name; brid -> {(season, franchise)}
    minutes = {}
    for y in range(1980, 2027):
        for brid, tm, mins, name in json.load(gzip.open(f'{GM}/facts/totals_{y}.json.gz')):
            if tm in ('TOT', '2TM', '3TM', '4TM'):
                continue
            f = franchise_br(tm)
            roster[(season_label(y), f)].add(brid)
            names.setdefault(brid, name)
            played[brid].add((season_label(y), f))
            minutes[(brid, season_label(y), f)] = minutes.get((brid, season_label(y), f), 0) + (mins or 0)
    return roster, names, played, minutes


def main():
    guard('build_history.py')
    br = json.load(open(os.path.join(HERE, 'out', 'history_br.json')))
    es = json.load(open(os.path.join(HERE, 'out', 'history_espn.json'))) if os.path.exists(os.path.join(HERE, 'out', 'history_espn.json')) else {'ids': {}, 'seasons': {}}
    # player-season-team universe: BR totals (who actually played), 1979-80 on
    roster, names, played, minutes = rosters()
    # sources -> rows[(brid, season)][franchise] = {src: amount}
    rows = defaultdict(lambda: defaultdict(dict))
    urls = {}
    for key, v in br.items():
        code, y = key.rsplit('-', 1)
        s, f = season_label(int(y)), franchise_br(code)
        for brid, name, amt in v.get('rows', []):
            if brid and amt == 0:
                # BR lists two-way players at $0: a placeholder, not a salary (two-way pay is not Team Salary)
                rows[(brid, s)][f]['br_zero'] = True
                urls[('br', s, f)] = v['url']
                names.setdefault(brid, name)
            elif brid:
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
                    cm = re.search(r'\b(?:c|counts)\s*\$\s*([\d,]{4,})|\bc\$([\d,]{4,})', r['note'])
                    if cm:                        # Bender's note: the amount that counts on the cap ("min, c $884,293")
                        rows[(cands[0], s)][f]['bender_counts'] = int((cm.group(1) or cm.group(2)).replace(',', ''))
                    urls[('bender', s)] = r['url']
    # Bender rows left under a name (Ron Artest, filed by Savant as Metta World Peace) join the player whose ESPN
    # figure for that season is the same salary (within $1,000), when he played that season, has no Bender row that
    # season, and exactly one such player exists.
    espn_fig = defaultdict(dict)             # season -> brid -> ESPN figure
    for b, x in es['ids'].items():
        for ss, rec in (es['seasons'].get(x.get('chosen')) or {}).items():
            if rec[0]:
                espn_fig[ss][b] = rec[0]
    merged = 0
    for (nb, s) in [k for k in rows if k[0].startswith('name:')]:
        for f, nt in list(rows[(nb, s)].items()):
            if not nt.get('bender'):
                continue
            m = [b for b, v in espn_fig.get(s, {}).items() if abs(v - nt['bender']) <= 1000
                 and any(ss == s for ss, _ in played[b]) and not any(t.get('bender') for t in (rows.get((b, s)) or {}).values())]
            if len(m) == 1:
                rows[(m[0], s)][f].update(nt)
                rows[(m[0], s)][f]['merged_name'] = nb[5:]
                del rows[(nb, s)][f]
                merged += 1
        if not rows[(nb, s)]:
            del rows[(nb, s)]
    print('Bender name rows matched through ESPN (same season, same salary):', merged)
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
            val = lambda t: t.get('bender') or t.get('br') or 0
            match = [f for f, t in have.items() if any(abs(sal - (t.get(k) or -1e12)) <= 1000 for k in ('bender', 'br'))]
            teams_played = {ff for ss, ff in played[brid] if ss == s}
            unlisted = [ff for ff in teams_played if ff not in have]
            split = sum(val(t) for t in have.values())
            if match:
                f, full = match[0], False
            elif len(have) > 1 and split and abs(sal - split) / max(sal, split) <= 0.02:
                # one contract split across teams (or a trade and a waiver): ESPN gives the whole, the other source
                # the parts. ESPN confirms the total; the parts stay as listed.
                for t in have.values():
                    t['espn_total'] = sal
                    t['espn_id'] = best
                continue
            elif unlisted and have and all(abs(sal - val(t)) / max(sal, val(t) or 1) >= 0.15 for t in have.values()):
                # he played for a team with no row and ESPN matches none of his rows: ESPN's record is a contract of
                # uncertain team (Ratliff 2007-08: DET's rest-of-season deal beside MIN's dead money; Baker 2004-05:
                # the original Boston figure beside Bender's settlement and Knicks rows). Kept, never added to a team.
                UNPLACED[(brid, s)] = {'espn': sal, 'espn_id': best, 'rows': {k: val(t) for k, t in have.items()},
                                       'played_for_unlisted': sorted(unlisted)}
                continue
            elif len(have) == 1:
                f, full = next(iter(have)), False
            else:
                f = next(iter(teams_played)) if len(teams_played) == 1 else last_team.get((brid, s))
                full = len(teams_played) > 1
            if not f:
                continue
            rows[(brid, s)][f]['espn'] = sal
            rows[(brid, s)][f]['espn_id'] = best
            if full:
                rows[(brid, s)][f]['espn_full_season'] = True
    # Second pass, after ESPN placement: a Bender row still under a name (an old or variant name: "Wes Matthews",
    # "Jose Juan Barea", "Enes Kanter", "Dennis Schroeder") joins the one player on that team that season whose row has
    # only ESPN's figure, when the names agree on surname (accents ignored) or first name and the figures are within
    # 25% (Bender's 2011-12 figures are lockout pay; ESPN's are cap hits). Both figures then stand on one row.
    merged2 = 0
    for (nb, s) in [k for k in rows if k[0].startswith('name:')]:
        for f, nt in list(rows[(nb, s)].items()):
            if not nt.get('bender'):
                continue
            cand = [b for (b, ss), t in rows.items() if ss == s and not b.startswith('name:') and f in t
                    and t[f].get('espn') and not t[f].get('bender') and not t[f].get('br')
                    and abs(t[f]['espn'] - nt['bender']) / max(t[f]['espn'], nt['bender']) < 0.25
                    and same_person(nb[5:], names.get(b) or '')]
            if len(cand) == 1:
                rows[(cand[0], s)][f].update(nt)
                rows[(cand[0], s)][f]['merged_name'] = nb[5:]
                del rows[(nb, s)][f]
                merged2 += 1
        if not rows[(nb, s)]:
            del rows[(nb, s)]
    print('Bender name rows matched to an ESPN-only row on the same team (name variants):', merged2)
    for (b, s), teams in rows.items():
        k = 'bender' if s < '2016-17' else 'br'
        tot = sum(t.get(k) or 0 for t in teams.values())
        if tot:
            SECOND[(b, s)] = tot
    # Module 2 (2026-27) joins as-is
    cur = json.load(open(os.path.join(DATA, 'contracts_current.json')))['contracts']
    for c in cur:                          # so the wrong-year check can see a 2025-26 ESPN figure that is 2026-27's
        for x in c.get('seasons', []):
            if x.get('season') == '2026-27' and x.get('cap_hit') and c.get('br_id'):
                SECOND[(c['br_id'], '2026-27')] = SECOND.get((c['br_id'], '2026-27'), 0) + x['cap_hit']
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
            if tag == 'not_available' and v.get('br_zero'):
                tw = (brid, s) in two_way_set()
                det = {'br_lists_zero': True, 'two_way': tw,
                       'note': ('two-way contract: Basketball-Reference lists it at $0 and no other source gives a figure; '
                                'two-way pay is not counted in Team Salary') if tw else
                               'Basketball-Reference lists $0 and no other source gives a figure'}
            r = {'player': names.get(brid), 'br_id': brid, 'season': s, 'team': f,
                 'cap_hit': chosen, 'verification': tag, 'marker': marker, 'partial_list': s in PARTIAL and not espn,
                 'full_season': bool(same_br or v.get('espn_full_season')), 'sources': [x for x in (
                     {'source': 'ESPN', 'value': espn, 'url': f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{v['espn_id']}/contracts/{int(s[:4]) + 1}"} if espn else None,
                     {'source': 'Patricia Bender', 'value': bnd, 'url': urls.get(('bender', s))} if bnd else None,
                     {'source': 'Basketball-Reference', 'value': brv, 'url': urls.get(('br', s, f)),
                      'independent': not pre} if brv else None) if x],
                 'detail': det}
            one_year_minimum(r, espn, brid, s, f, v.get('bender_counts'))
            r['figure_basis'] = figure_basis(r, espn, bnd, brv)
            if v.get('espn_total'):
                r['detail']['espn_total_confirmed'] = {'espn': v['espn_total'], 'note': "ESPN's whole-season figure matches this player's listed team amounts added together (within 2%)"}
            pg = PARTIAL_GUARANTEE.get((brid, f, s))
            if pg and chosen:
                r['detail']['partial_guarantee'] = {'listed': chosen, **pg}
                r['cap_hit'], r['cash'] = pg['counted'], pg['counted']
                r['figure_basis'] = 'guaranteed part of a waived contract (reported)'
            ce = CAREER_ENDING.get((brid, f))
            if ce and s in ce['seasons']:
                r['excluded'] = True
                r['cash'] = chosen
                r['detail']['career_ending'] = {'note': 'paid, not counted in Team Salary (2017 CBA Art. VII s.4(h))',
                                                'rule': ce['rule'], 'source': ce['source'], 'fact': ce['fact']}
            hc = HAND.get(s, {}).get(brid)
            if hc and r['detail'].get('hand_checked') is None:
                r['detail']['hand_checked'] = {**hc, 'was': {'tag': r['verification'], 'figure': r['cap_hit']}}
                r['verification'], r['marker'], r['cap_hit'] = 'hand_checked', None, hc['figure']
                r['figure_basis'] = f"hand-checked ({hc['reference']})"
            pf = PARTIAL_FIGURE.get((brid, f, s))
            if pf:
                r['partial'] = pf
            ta = TEAM_AT.get(f'{s}|{f}') or {}
            r['team_code'], r['team_name'] = ta.get('code', f), ta.get('name')
            if v.get('amnesty'):
                r['amnesty'] = True
                r['cash'] = chosen
                r['detail']['amnesty'] = 'amnestied: paid, not counted in Team Salary (2011 CBA Art. VII s.12(f)(5))'
            if v.get('bender_paid'):
                r['cash'] = v['bender_paid']
                r['detail']['lockout'] = 'Bender\'s paid figure (lockout season) kept as cash'
            out.append(r)
            report_c[(s, tag)] += 1
    dead_money_labels(out, played)
    reasons(out)
    print('Bender name rows linked to the one man on that roster with no salary (B99):', len(link_names(out, roster, names)))
    nba_ids(out, cur)
    json.dump({'built': 'build_history.py', 'rows': out,
               'espn_unplaced': [dict(v, br_id=b, season=s) for (b, s), v in sorted(UNPLACED.items())]},
              open(os.path.join(DATA, 'salaries_history.json'), 'w'))
    print('ESPN figures kept but not placed on a team:', len(UNPLACED))
    coverage = coverage_report(out, played)
    teams = team_seasons(out, roster, names, minutes)
    control = years_of_control(out)
    write_report(report_c, coverage, teams, control)


def figure_basis(r, espn, bnd, brv):
    """Which figure the row's number is, in words for the tab."""
    v = r['cap_hit']
    if v is None:
        return None
    if r['detail'].get('one_year_minimum'):
        return 'CBA one-year minimum: the amount that counts (paid figure kept as cash)'
    who = [n for n, x in (('ESPN cap hit', espn), ("Patricia Bender's team list", bnd), ('Basketball-Reference team list', brv)) if x == v]
    return ' = '.join(who) if who else 'agreeing figures (within $1,000)'


def dead_money_labels(rows, played):
    """A row is dead money when the player has no games for that team that season and his last move with that team
    before the season's end was a waiver or release (GM Savant's ledger), with no later signing by it: a waived player
    still being paid (Alec Kessler, MIA 1995-96, waived Nov 2, 1994). Retiring counts the same way (Ricky Rubio, CLE
    2024-25 on, retired Jan 4, 2024)."""
    ev = defaultdict(list)
    for e in json.load(open(os.path.join(GM, 'ledger_events.json'))):
        if e['asset'].startswith('player:') and e['kind'] not in ('repair', 'opening'):
            ev[e['asset'][7:]].append(e)
    lg = season_end.last_games()
    opener = {s: min(min(d) for d in t.values() if d) for s, t in json.load(open(os.path.join(GM, 'games.json'))).items() if any(t.values())}
    n, dropped, claimed = 0, [], []
    for r in rows:
        b, s, f = r['br_id'], r['season'], r['team']
        if not r['cap_hit'] or (s, f) in played.get(b, set()) or s not in lg:
            continue
        end = max(lg[s].values())
        mine = [e for e in ev.get(b, []) if e['date'] <= end and f in (season_end._team(e['from'], s), season_end._team(e['to'], s))]
        if mine and mine[-1]['kind'] in ('waive', 'release', 'retired') and season_end._team(mine[-1]['from'], s) == f:
            # claimed off waivers by another team: it took over the contract, so nothing is owed here (Adam, Nov 29: Micah
            # Potter). Claimed before the season, the row is dropped; during it, the figure is what the source lists for
            # his time here and is not dead money. An amnestied player's partial claim leaves the rest owed (Carlos
            # Boozer, CHI 2014-15: Art. VII, Amnesty Waiver Procedure).
            w = mine[-1]['date']
            cl = next((e for e in ev[b] if e['kind'] == 'claim' and w <= e['date'] <= end and season_end._team(e['to'], s) != f
                       and not any(x['kind'] in ('sign', 're-sign') and w <= x['date'] < e['date'] for x in ev[b])), None)
            if cl and mine[-1]['kind'] != 'retired' and not r.get('amnesty'):
                if cl['date'] < opener.get(s, ''):
                    r['_claimed'] = True
                    dropped.append((r['player'], s, f, r['cap_hit'], cl['date'], cl['to']))
                else:
                    r['detail']['claimed'] = {'waived': w, 'claimed': cl['date'], 'by': season_end._team(cl['to'], s), 'source': cl.get('source'),
                                              'note': 'claimed off waivers during the season: the figure is what the source lists for this team, not money still owed'}
                    claimed.append((r['player'], s, f, r['cap_hit'], cl['date'], cl['to']))
                continue
            r['dead_money'] = True
            r['detail']['dead_money'] = {'waived': mine[-1]['date'], 'source': mine[-1].get('source'),
                                         'note': 'waived or released earlier and still being paid (no games for the team this season)'}
            n += 1
    rows[:] = [r for r in rows if not r.pop('_claimed', False)]
    print('rows labelled dead money (waived, still paid):', n)
    print('claimed off waivers, so not dead money:', 'dropped', dropped, 'relabelled', claimed)


def reasons(rows):
    """Every shown number equals one of its sources or carries the reason it differs (Adam's audit rule, Nov 25)."""
    for r in rows:
        v = r['cap_hit']
        if v is None:
            continue
        cm = (r['detail'].get('one_year_minimum') or {})
        if cm.get('source') == "Bender's note":
            bu = next((x.get('url') for x in r['sources'] if x['source'] == 'Patricia Bender'), None)
            r['sources'].append({'source': "Patricia Bender (her note: the amount that counts)", 'value': cm['counts_as'], 'url': bu})
        d = r['detail']
        if any(x['value'] is not None and abs(x['value'] - v) <= 1000 for x in r['sources']) and not (
                cm or d.get('partial_guarantee') or d.get('hand_checked') or d.get('career_ending')):
            continue
        r['reason'] = ('one-year minimum: only the part not reimbursed by the league is Salary ({})'.format(cm.get('rule')) if cm else
                       'only the guaranteed part of a waived contract counts' if d.get('partial_guarantee') else
                       'checked by hand: ' + d['hand_checked'].get('reference', '') if d.get('hand_checked') else
                       'career-ending injury or illness: paid, not counted in Team Salary' if d.get('career_ending') else None)
        if cm.get('source') == "Bender's note":
            r['reason'] += f"; Bender's note gives the counted amount, paid ${cm['paid']:,}"


def _name_words(x):
    import unicodedata
    x = unicodedata.normalize('NFKD', x).encode('ascii', 'ignore').decode().lower().replace('oe', 'o')
    return re.sub(r"[^a-z ]", '', x).split()


def same_surname(a, b):
    """Same surname, accents, hyphens and oe/o ignored, close spelling ("sasha kravtosov", Viacheslav Kravtsov)."""
    import difflib
    x, y = _name_words(a), _name_words(b)
    return bool(x and y) and difflib.SequenceMatcher(None, x[-1], y[-1]).ratio() >= 0.85


def same_person(a, b):
    """Two spellings of one name: same surname (accents and oe/o ignored, close spelling) or same first name."""
    x, y = _name_words(a), _name_words(b)
    if not x or not y:
        return False
    return same_surname(a, b) or x[0] == y[0]


# ---- B99: a team-season short a linked salary ------------------------------------------------------------------
# A team-season is complete when every man who played for it has a salary on file that season (team_seasons). Dec 2026:
# 58 finished team-seasons from 2011-12 on were not, so GM Savant left out their payroll and tax bill (70 GM rows; Jon
# Horst lost MIL 2023-24), though their Team Salary was already right in most. Each tipped on one or two men, in four
# kinds: (A) a salary Bender filed under a spelling no pass linked ("name:patrick mills"); (B) a two-way player
# Basketball-Reference lists at $0; (C) a two-way deal running on into the next season; (D) a salary on no source.
# A, B and C are handled below; D stays left out, with the men named (coverage_reason). Nothing is estimated.
LINK_FROM = '2005-06'
# (A) The link runs from 2005-06, the seasons GM Savant prices. The same rule finds 92 more before then (1990-91 to
# 2004-05: "armon gilliam" for Armen Gilliam, "mugssy bogues", "predrag stojakovic"), each right on a read, but left
# for Adam (B99's pull request lists them): every link also gives its man years of control in GM Savant (gm_feed's
# control rows), which moves those GMs' values, and no pre-2005 payroll is shown. Only the surname half of
# same_person() is used: its first-name half joins "name:kevin gamle" (SAC 1998-99: Kevin Gamble, who did not play that
# season) to Kevin Ollie, the one Kevin on that roster without a salary.
NAME_CHANGED = {
    # a Bender spelling that shares no surname with Basketball-Reference's, linked by hand: the man changed his name
    'jeff pendergraph': ('pendeje02', 'Jeff Ayres: born Jeff Pendergraph, he took the surname Ayres in 2013, and '
                                      'Basketball-Reference files every season under it (POR 2009-10, IND 2011-12 and 2012-13)'),
}


def link_names(rows, roster, names):
    """(A) A salary row Bender filed under a name no pass above linked joins the one man on that team's roster that
    season who has no salary on file, when their surnames agree (same_surname) and no other name row on the team-season
    claims him; or, for a changed name, the man NAME_CHANGED gives. Exact season and team only, from LINK_FROM. The row
    keeps its figure and sources; br_id and player become his, and detail.name_link keeps the spelling.
    Measured Dec 10 2026 on the rows on file: 22 links, 2005-06 to 2015-16 (Patty Mills, SAS 2012-13 to 2015-16, as
    "patrick mills"; Langston Galloway as "langson galloway"; Viacheslav Kravtsov as "sasha kravtsov" and "sasha kravtosov").
    None is a figure one_year_minimum() would have adjusted had the row been his from the start. -> [(row, br_id)]"""
    sal = {(r['br_id'], r['season']) for r in rows if r['cap_hit']}
    by = defaultdict(list)
    for r in rows:
        if str(r['br_id']).startswith('name:') and r['cap_hit'] and r['season'] >= LINK_FROM:
            by[(r['season'], r['team'])].append(r)
    out = []
    for (s, f), rs in sorted(by.items()):
        miss = sorted(b for b in roster.get((s, f), ()) if (b, s) not in sal)
        cand = []
        for r in rs:
            nm = r['br_id'][5:]
            hand = NAME_CHANGED.get(nm)
            cand.append([hand[0]] if hand and hand[0] in miss else [b for b in miss if same_surname(nm, names.get(b) or '')])
        for r, c in zip(rs, cand):
            if len(c) != 1 or sum(1 for x in cand if c[0] in x) != 1:
                continue
            nm, b = r['br_id'][5:], c[0]
            r['br_id'], r['player'] = b, names.get(b)
            r['detail']['name_link'] = {'as_written': nm, 'rule': 'name changed' if nm in NAME_CHANGED else 'same surname',
                                        'note': NAME_CHANGED[nm][1] if nm in NAME_CHANGED else
                                        "Bender's spelling; the one man on this roster that season with no other salary on file"}
            out.append((r, b))
    return out


def one_year_minimum(r, espn, brid, s, f, counts=None):
    """Bender and BR list what a minimum player is PAID. On a one-year (10-day, rest-of-season) minimum, only part of
    that is Salary (rules minimum_cap_hit*). When the figure is the season's minimum for a player old enough for the
    rule, and GM Savant's ledger shows him signing a contract that season that is not labelled multi-year, the cap
    hit is the rule's amount and the paid figure is kept as cash. ESPN reports the cap hit, so a row using ESPN's
    figure is left alone; a row using Bender's or BR's figure (ESPN absent, or ESPN's figure lost a dispute or was
    filed in the wrong year) gets the rule. Full-season figures only (prorated 10-day amounts stay as paid)."""
    v = r['cap_hit']
    mc = E.min_cap_rule(s)
    yos = (TH.get(s, {}).get('minimum_scale') or {}).get('yos') or {}
    if (espn and v == espn) or not v or not mc or r.get('amnesty') or r.get('excluded'):
        return
    n = [int(k) for k, x in yos.items() if x == v and int(k) >= mc[0]]
    if counts and counts < v and not (n and yos.get(str(mc[1])) and counts > yos[str(mc[1])] * 0.9):
        # Bender states the counted amount (prorated deals included): used as the cap hit, checked against the rule
        r['cash'], r['cap_hit'] = v, counts
        rule_amt = yos.get(str(mc[1])) if n else None
        r['detail']['one_year_minimum'] = {'paid': v, 'counts_as': counts, 'rule': mc[2], 'source': "Bender's note",
                                           'rule_agrees': (rule_amt == counts) if rule_amt else None}
        return
    if not n:
        return
    if counts and counts != yos.get(str(mc[1])):
        r['detail']['bender_counts_differs'] = counts      # e.g. Prigioni 2015-16: $947,726 vs the scale's figure
    moves, _ = season_end.player_moves(SEASONS)
    signs = [e for e in moves.get((brid, s), []) if e['kind'] in ('sign', 're-sign')]
    if not signs or any(e.get('contract') == 'multi-year' for e in signs):
        r['detail']['minimum_not_adjusted'] = 'paid the minimum, but no one-year signing on the ledger: left as paid'
        return
    r['cash'] = v
    r['cap_hit'] = yos[str(mc[1])]
    r['detail']['one_year_minimum'] = {'paid': v, 'counts_as': r['cap_hit'], 'rule': mc[2],
                                       'signing': [{'date': e['date'], 'team': e['to'], 'contract': e.get('contract'),
                                                    'source': e.get('source')} for e in signs]}


SEASONS = {season_label(y) for y in range(1980, 2027)}


def verify(a, b, br_checker, s, brid, teams, v):
    """a = ESPN (cap hit), b = the independent second source for the era. -> tag, figure, marker, detail."""
    det = {}
    rules = rule_values(s, brid, [x for x in (a, b, br_checker, v.get('br')) if x])
    hit = lambda x: [k for k, val in rules.items() if val == x]
    if a and b:
        if abs(a - b) <= 1000:
            # agree within rounding: show the figure matching a CBA rule, else the one given to the dollar (ESPN rounds some
            # figures to $1,000 or $100)
            tz = lambda x: len(str(x)) - len(str(x).rstrip('0'))
            v = b if (hit(b) and not hit(a)) or (not hit(a) and tz(a) > tz(b)) else a
            return 'two_source', v, None, {'rule_match': hit(v) or hit(a) or hit(b) or None,
                                           **({'rounded_figure': a if v == b else b} if a != b else {})}
        for k in (-1, 1):                       # wrong-year filing: ESPN's figure is the other source's next/previous season
            s2 = f'{int(s[:4]) + k}-{str(int(s[:4]) + k + 1)[2:]}'
            o = SECOND.get((brid, s2))
            if o and abs(a - o) <= 1000:
                return ('rule_confirmed' if hit(b) else 'reported'), b, None, {'espn_error': f'wrong year (ESPN {s} = {s2} elsewhere)', 'one_source': True}
        mc = E.min_cap_rule(s)
        mins = {val for k, val in rules.items() if k.startswith('minimum (') and 'contract year' not in k
                and mc and int(k.split('(')[1].split()[0]) >= mc[0]}
        two = next((val for k, val in rules.items() if k.startswith('minimum cap hit')), None)
        if a == two and b in mins:
            return 'rule_confirmed', a, None, {'measures': 'ESPN cap hit, other source cash (one-year minimum)', 'cash': b}
        gap = abs(a - b) / max(a, b)
        if gap >= 0.15:
            # ESPN's history is player-level (its team is his last team); the other source lists by team. A gap this
            # size is usually a different contract (Christie 2005-06: ESPN's Orlando figure on Dallas's row), so the
            # team-level figure is used; both stay shown, with the flag.
            return 'disputed', b, 'flag', {'gap': round(gap, 4), 'values': [a, b], 'figure_used': 'team-level list'}
        # a finished season: the team-level list's figure (Bender, BR from 2016-17), since the tax counts what was
        # earned by season's end; ESPN's cap hit carries bonuses counted as likely at the start (Adam, Nov 25 2026)
        # ...unless ESPN's figure is the rookie scale and the list's is not (the rules come first: Kyrie Irving
        # 2012-13 is 120% of the 2011 CBA's Exhibit B scale at ESPN; Bender has the old scale's raises). Only the
        # rookie scale fixes every year of a deal: a maximum or an exception fixes the first year only (Towns
        # 2025-26: ESPN's 35%-of-cap figure, BR's his 2024-25 salary plus 8%), and minimums match by coincidence.
        fixed = lambda x: [k for k in hit(x) if k.startswith('rookie scale')]   # fixed in every year of the deal
        if fixed(a) and not fixed(b):
            return 'disputed', a, 'quiet', {'gap': round(gap, 4), 'values': [a, b], 'figure_used': 'ESPN (a CBA-fixed amount)',
                                            'rule_match': fixed(a)}
        return 'disputed', b, 'quiet', {'gap': round(gap, 4), 'values': [a, b], 'figure_used': 'team-level list',
                                        **({'espn_matches_rule': hit(a)} if hit(a) else {})}
    one = a or b or br_checker or v.get('br')
    if one is None:
        return 'not_available', None, None, {}
    if hit(one):
        return 'rule_confirmed', one, None, {'rule_match': hit(one)}
    return 'reported', one, None, {'one_source': True}


UNPLACED = {}   # (brid, season) -> an ESPN figure matching none of his team rows, kept but not counted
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
    mc = E.min_cap_rule(s)
    if mc and (ms.get('yos') or {}).get(str(mc[1])):
        out[f'minimum cap hit ({mc[1]} years of service)'] = ms['yos'][str(mc[1])]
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


def one_id(rows):
    """NBA Savant's one-id map (moved_player_ids.json, Nov 26 2026): a Basketball-Reference id whose player holds an NBA
    id joins it, and salary rows kept under his name alone (never matched: "name:dan schayes") go to his
    Basketball-Reference id when that season and team have no row there. -> {br_id: nba id}"""
    p = os.path.join(HERE, '..', 'moved_player_ids.json')
    moved = {k[3:]: v['to'] for k, v in json.load(open(p))['moved'].items()} if os.path.exists(p) else {}
    br_of = {v: k for k, v in moved.items()}
    have = {(r['br_id'], r['season'], r['team']) for r in rows}
    for r in rows:
        if not str(r['br_id']).startswith('name:'):
            continue
        c = br_crosswalk.canonical_id(r['br_id'], r['player'] or '')
        b = br_of.get(c)
        if b and (b, r['season'], r['team']) not in have:
            r['br_id'] = b
            have.add((b, r['season'], r['team']))
        elif b:                                  # the same salary filed under both spellings, one source each: one row
            o = next(x for x in rows if (x['br_id'], x['season'], x['team']) == (b, r['season'], r['team']))
            if o['cap_hit'] == r['cap_hit']:
                o['sources'] = o['sources'] + r['sources']
                r['_merged'] = True
    rows[:] = [r for r in rows if not r.pop('_merged', False)]
    return moved


SUFFIXES = {'jr', 'sr', 'ii', 'iii', 'iv'}


def loose_name(name):
    """B99: a looser name key than br_crosswalk's exact one, for the salary layer's NBA ids only: accents, periods and
    apostrophes dropped, ı (dotless) folded to i and ß to ss, a suffix (Jr., Sr., II to IV) dropped, and initials run
    together ("D. J." and "DJ" alike). "Jimmy Butler" / "Jimmy Butler III", "A.J. Green" / "AJ Green", "Ömer Aşık"
    (exactly: "omer asık")."""
    import unicodedata
    x = (name or '').lower().replace('ı', 'i').replace('ß', 'ss')
    x = ''.join(c for c in unicodedata.normalize('NFD', x) if unicodedata.category(c) != 'Mn')
    x = re.sub(r"['’]", '', x).replace('.', ' ').replace(',', ' ')
    w = x.split()
    while len(w) > 2 and w[-1] in SUFFIXES:     # at the end only: "JR Smith" keeps his first name
        w.pop()
    out, init = [], False
    for t in w:                                  # single letters in a row are one set of initials: "d j stewart"
        if len(t) == 1 and init:
            out[-1] += t
        else:
            out.append(t)
            init = len(t) == 1
    return ' '.join(out)


_LOOSE = None


def _loose_index():
    global _LOOSE
    if _LOOSE is None:
        from nba_api.stats.static import players as SP
        _LOOSE = defaultdict(set)
        for p in SP.get_players():
            _LOOSE[loose_name(p['full_name'])].add(p['id'])
    return _LOOSE


def nba_ids(rows, cur):
    moved = one_id(rows)
    idx = dict(moved)
    loose = {}
    alt = defaultdict(set)              # B99: the spelling a linked name row was filed under also names him
    for r in rows:
        nl = (r.get('detail') or {}).get('name_link')
        if nl:
            alt[r['br_id']].add(nl['as_written'])
    for r in rows:
        b = r['br_id']
        if b not in idx:
            c = br_crosswalk.canonical_id(b, r['player'] or '')
            idx[b] = c if isinstance(c, int) else None
            if idx[b] is None and not str(b).startswith('name:'):
                ids = set().union(*(_loose_index().get(loose_name(x), set()) for x in {r['player'] or '', *alt[b]}))
                if len(ids) == 1:
                    loose[b] = next(iter(ids))
        r['nba_id'] = idx[b]
    # B99: br_crosswalk.canonical_id matches nba_api's offline list by exact name, so 152 Basketball-Reference ids (450
    # salary rows, 408 from 2005-06) had no NBA id and dropped out of a join on nba.salaries: "Jimmy Butler" is "Jimmy
    # Butler III" there, "A.J. Green" "AJ Green", and "Ömer Aşık" normalises to "omer asık". A Basketball-Reference id
    # with no exact match takes the loose key's id when the loose key finds exactly one, no other Basketball-Reference
    # id holds that id by exact name and no second loose key wants it; against a salary kept under a name alone the
    # one-id rule below decides, as it would for an exact match (Vítor Faverani: "name:vitor faverani" held his id, and
    # the Basketball-Reference id keeps it). canonical_id itself is unchanged: GM Savant's whole ledger keys through it,
    # and loosening it there would move GM results. Namesakes stay unlinked (Mike Dunleavy Sr. and Jr.).
    taken = {i for b, i in idx.items() if i is not None and not str(b).startswith('name:')}
    want = Counter(loose.values())
    for b, i in loose.items():
        if i not in taken and want[i] == 1:
            idx[b] = i
    # one NBA id, one player: where two keys find the same id by name (a salary never matched to a Basketball-Reference
    # id, or a namesake: the two Marcus Thorntons), the Basketball-Reference id with the most seasons keeps it and the
    # other stays unlinked (its salary still counts in its team's payroll)
    n = Counter(r['br_id'] for r in rows)
    keys = defaultdict(set)
    for b, i in idx.items():
        if i is not None:
            keys[i].add(b)
    for i, bs in keys.items():
        bs = [b for b in bs if b in n]
        if len(bs) > 1:
            keep = max(bs, key=lambda b: (not str(b).startswith('name:'), n[b], b))
            for b in bs:
                if b != keep:
                    idx[b] = None
    for r in rows:
        r['nba_id'] = idx[r['br_id']]


def coverage_report(rows, played):
    """Per season: Savant player-seasons (BR totals, who played) with a salary, without, and salaries with no
    player-season (dead money, players who never appeared)."""
    have = {(r['br_id'], r['season'], r['team']) for r in rows if r['cap_hit']}
    have_ps = {(b, s) for b, s, _ in have}
    tw = two_way_set() | {(b, s) for b, s, f in two_way_held(rows) if (s, f) in played.get(b, ())}
    out = {}
    for y in range(1980, 2027):
        s = season_label(y)
        ps = {(b, s) for b, xs in played.items() for (ss, f) in xs if ss == s}
        sal = {(b, ss) for b, ss in have_ps if ss == s}
        miss = ps - sal
        two = {k for k in miss if k in tw}
        out[s] = {'player_seasons': len(ps), 'with_salary': len(ps & sal), 'without': len(miss - two),
                  'two_way_no_figure': len(two), 'salaries_without_player_season': len(sal - ps)}
    return out


_TW = None


def minimum_amounts(season):
    """A season's first-year minimum salaries, one by years of service (B66). A converted two-way player signs a new
    deal, so the later years of a multi-year minimum cannot be his: with them, nearly any figure matched "a minimum for
    the days" (Garrison Mathews, HOU 2021-22, read as a 10-YOS minimum's 4th year; review of #145)."""
    m = TH.get(season, {}).get('minimum_scale') or {}
    return tuple(sorted(x for x in set((m.get('yos') or {}).values()) if x))


def two_way_set():
    """{(brid, season)} with a two-way signing on GM Savant's ledger that season (two-way contracts from 2017-18)."""
    global _TW
    if _TW is None:
        moves, _ = season_end.player_moves(SEASONS)
        _TW = {k for k, evs in moves.items() if any(e['kind'] in ('sign', 're-sign') and e.get('contract') == 'two-way' for e in evs)}
    return _TW


from tax_bills import ESTIMATE, tax_bill  # noqa: E402,F401  (B40's one rule; fill_tax_bills.py uses it too)


def two_way_held(rows):
    """B99: {(brid, season, franchise): why} two-way players with no figure that two_way_set() cannot see, because the
    ledger has no two-way signing for them inside that season's window (July 1 to the last regular-season game):
    (B) Basketball-Reference lists him on that team at $0, its placeholder for a two-way contract (the row kept with
        cap_hit null and detail.br_lists_zero; "two-way pay is not Team Salary"), from 2017-18, the first season of
        two-way contracts. Measured Dec 10 2026: 14 men left seasons out this way, 2017-18 to 2021-22 (Alex Caruso, LAL
        2018-19; Amir Coffey, LAC 2020-21). Josh Hall, OKC 2020-21, is one: the ledger has only his exhibit 10, and
        Basketball-Reference's $0 says it became a two-way (REVIEW).
    (C) a two-way contract running on into the next season: his last move on the ledger before that season's July 1 is
        a two-way signing with the team, dated in the season just before (a two-year deal, or one signed late in the
        season), and his next move comes after the team's first game (nothing ended it first: a waiver, a lapse, a
        trade, another contract). One season on, never two: the CBA's two-way term is at most two. Lindell Wigginton,
        MIL 2023-24: re-signed two-way Mar 7 2023, waived Jan 7 2024. REVIEW: the ledger has no game dates per player,
        so "before he plays" is read as "before the team's first game". Measured Dec 10 2026: 12 men, 2018-19 to
        2025-26; one more than the list B99 started from (John Holland, CLE 2018-19: two-way Sep 8 2017, waived Nov 9
        2018, one minute played). An exhibit 10 on the ledger is not a two-way.
    Either counts only where he played for that team and has no salary on file that season (coverage_of)."""
    out = {}
    for r in rows:
        if (r.get('detail') or {}).get('br_lists_zero') and r['cap_hit'] is None and r['season'] >= '2017-18':
            out[(r['br_id'], r['season'], r['team'])] = 'Basketball-Reference lists him at $0, its two-way placeholder'
    moves = defaultdict(list)
    for e in json.load(open(season_end.LEDGER)):
        if e['asset'].startswith('player:') and e['kind'] not in ('repair', 'opening'):
            moves[e['asset'][7:]].append(e)
    games = json.load(open(season_end.GAMES))
    for b, evs in moves.items():
        for i, e in enumerate(evs):
            if e['kind'] not in ('sign', 're-sign') or e.get('contract') != 'two-way':
                continue
            y = (int(e['date'][:4]) if e['date'][5:] >= '07-01' else int(e['date'][:4]) - 1) + 1
            s = season_label(y + 1)
            f = season_end._team(e['to'], s)
            first = min((games.get(s) or {}).get(f) or [None])
            nxt = evs[i + 1] if i + 1 < len(evs) else None
            if first and (nxt is None or nxt['date'] > first):
                out.setdefault((b, s, f), f"two-way with {f} signed {e['date']}, running on into {s}")
    return out


def left_out_reason(missing):
    """B99: why a team-season is left out, naming the men (most minutes first, four at most) and their minutes."""
    if not missing:
        return None
    ps = [f"{m['player'] or m['br_id']} ({m['minutes']:,} minute{'' if m['minutes'] == 1 else 's'})" for m in missing[:4]]
    more = len(missing) - len(ps)
    txt = ', '.join(ps) + f' and {more} more' if more else ps[0] if len(ps) == 1 else ', '.join(ps[:-1]) + ' and ' + ps[-1]
    return 'no salary on file for ' + txt


def coverage_of(s, f, rs, rost, any_sal, held, names=None, minutes=None):
    """A team-season's coverage fields, as team_seasons writes them (fill_coverage.py writes the same into the rows on
    file, B99). complete = every player who played for the team has a salary on file that season (on this team's list
    or, traded mid-season, on another's); two-way players with no figure are left out (not in Team Salary): a two-way
    signing that season on the ledger (two_way_set), or B99's two_way_held. coverage_reason names the men a partial
    season is short; coverage_missing lists them (br_id, minutes for the team)."""
    listed = {r['br_id'] for r in rs if r['cap_hit']}
    two = {b for b in rost if ((b, s) in two_way_set() or (b, s, f) in held) and (b, s) not in any_sal}
    counted = rost - two
    share = len({b for b in counted if (b, s) in any_sal}) / len(counted) if counted else 0
    status = 'complete' if share >= 0.999 else 'partial'
    mins = lambda b: (minutes or {}).get((b, s, f), 0)
    missing = [{'br_id': b, 'player': (names or {}).get(b), 'minutes': mins(b)}
               for b in sorted((b for b in counted if (b, s) not in any_sal), key=lambda b: (-mins(b), b))]
    reason = None if status == 'complete' else left_out_reason(missing) or 'no Basketball-Reference totals for this team-season'
    return {'players_with_salary': len(listed), 'roster': len(rost), 'two_way_players_no_figure': len(two),
            'roster_share_with_salary': round(share, 3), 'coverage': status, 'coverage_reason': reason,
            'coverage_missing': [[m['br_id'], m['minutes']] for m in missing], 'dead_money_rows': sum(1 for r in rs if r['br_id'] not in rost)}


def reported_fields(rl, f):
    """A team-season's reported_* fields from its season's entry in reported_taxpayers.json (fill_coverage.py keeps
    the rows on file in step when a bill is added, B99)."""
    return {'reported_taxpayer': (f in rl['teams']) if rl else None,
            'reported_bill': (rl.get('bills') or {}).get(f) if rl else None,
            'reported_source': (rl.get('bills_source') if f in (rl.get('bills') or {}) and rl.get('bills_source') else rl.get('source')) if rl else None}


def team_seasons(rows, roster, names=None, minutes=None):
    by = defaultdict(list)
    any_sal = set()
    for r in rows:
        by[(r['season'], r['team'])].append(r)
        if r['cap_hit']:
            any_sal.add((r['br_id'], r['season']))
    held = two_way_held(rows)
    out = {}
    over_tax = defaultdict(dict)
    rep_lists = json.load(open(os.path.join(DATA, 'reported_taxpayers.json')))['seasons']

    def paid_tax(f, ss):
        """Was the team a taxpayer in season ss: the reported list where one exists, else our computed bill."""
        if ss in rep_lists:
            return f in rep_lists[ss]['teams'], 'reported'
        return over_tax[f].get(ss, False), 'computed'
    # tax and lines are judged at the start of each team's last regular-season game (season_end.py, GM ledger)
    end = season_end.tax_team_salaries(rows, {k[0] for k in by}, lambda s: (TH.get(s, {}).get('minimum_scale') or {}).get('yos'),
                                       minimum_amounts)
    for (s, f) in sorted(set(by) | {k for k in end if k[0] in {x[0] for x in by}}, key=lambda x: (x[0], x[1])):
        rs = by.get((s, f), [])
        listed_ts = sum(r['cap_hit'] or 0 for r in rs if not r.get('amnesty') and not r.get('excluded'))
        se = end.get((s, f))
        ts = se['team_salary'] if se else listed_ts
        rost = roster.get((s, f), set())
        ver = sum(1 for r in rs if r['verification'] in ('two_source', 'rule_confirmed'))
        cv = coverage_of(s, f, rs, rost, any_sal, held, names, minutes)
        line = E.team_line(s, ts) if TH[s]['salary_cap']['value'] else None
        pp = [paid_tax(f, f'{int(s[:4]) - k}-{str(int(s[:4]) - k + 1)[2:]}') for k in range(4, 0, -1)]
        prior = [x for x, _ in pp]
        rl = rep_lists.get(s, {})
        if 'repeaters' in rl:            # the season's reported list says who paid the repeater rate
            prior = [True] * 4 if f in rl['repeaters'] else [False] * 4
            rep_basis = f"reported ({rl['source']})"
        else:
            rep_basis = 'from ' + ', '.join(sorted({b for _, b in pp})) + ' taxpayer status of the prior seasons'
        tts = se['tax_team_salary'] if se else ts
        tax = E.luxury_tax(s, tts, prior) if TH[s]['tax_level'].get('status') != 'did_not_exist' else None
        tl = TH[s]['tax_level'].get('value')
        over_tax[f][s] = bool(tl and tts > tl)
        bill, bill_basis = tax_bill(rl, f, tax.value if tax else None)
        ta = TEAM_AT.get(f'{s}|{f}') or {}
        out[f'{s}|{f}'] = {'season': s, 'team': f, 'team_code': ta.get('code', f), 'team_name': ta.get('name'),
                           'team_salary': ts, 'team_salary_listed': listed_ts,
                           'tax_team_salary': tts, 'last_game': se['last_game'] if se else None,
                           'two_way_excluded': se['two_way_excluded'] if se else [],
                           'two_way_converted': se['two_way_converted'] if se else [],
                           'tax_adjustments': se['tax_adjustments'] if se else [],
                           'moved_in': se['moved_in'] if se else [], 'moved_out': se['moved_out'] if se else [],
                           'players_with_salary': cv['players_with_salary'],
                           'roster': cv['roster'], 'two_way_players_no_figure': cv['two_way_players_no_figure'],
                           'roster_share_with_salary': cv['roster_share_with_salary'], 'verified_rows': ver,
                           'coverage': cv['coverage'], 'coverage_reason': cv['coverage_reason'], 'coverage_missing': cv['coverage_missing'],
                           'line': line.value if line else None,
                           'tax_owed': tax.value if tax else None, 'tax_rules': tax.rules if tax else None,
                           'repeater': (tax.detail or {}).get('repeater') if tax else None,
                           'repeater_basis': rep_basis if tax and (tax.detail or {}).get('repeater') is not None else None,
                           **reported_fields(rl, f),
                           'tax_bill': bill, 'tax_bill_basis': bill_basis,
                           'dead_money_rows': cv['dead_money_rows'],
                           'timing_rules': ['tax_last_game_1999' if s < '2005-06' else 'tax_last_game_2005' if s < '2011-12' else 'tax_last_game_2011' if s < '2017-18' else 'tax_last_game_2017' if s < '2023-24' else 'tax_team_salary'],
                           'note': 'Team Salary at the start of the team\'s last regular-season game: salaries on file (cap hits where ESPN has them) placed with the team holding each contract then, by GM Savant\'s transaction ledger; waived players stay as dead money. Partial seasons understate it.'}
    json.dump({'teams': out}, open(os.path.join(DATA, 'team_payroll_history.json'), 'w'))
    return out


def years_of_control(rows):
    """For every ledger event (player, team, date): seasons left with salary on that team from that season on."""
    sal = defaultdict(set)
    for r in rows:
        if r['cap_hit']:
            sal[(r['br_id'], r['team'])].add(r['season'])
    ev = json.load(open(os.path.join(GM, 'ledger_events.json')))
    lg_end = {k: max(v.values()) for k, v in season_end.last_games().items() if v}
    out = []
    for e in ev:
        if not e['asset'].startswith('player:') or e['to'] in ('POOL', 'DRAFT', 'RETIRED'):
            continue
        b, f, d = e['asset'][7:], franchise_br(e['to']), e['date']
        y = int(d[:4]) if int(d[5:7]) >= 7 else int(d[:4]) - 1
        if d > lg_end.get(f'{y}-{str(y + 1)[2:]}', '9999'):
            y += 1      # after the regular season (draft night, June trades): control starts with the next season
        s = f'{y}-{str(y + 1)[2:]}'
        left, k = 0, 0
        while f'{y + k}-{str(y + k + 1)[2:]}' in sal[(b, f)]:
            left += 1
            k += 1
        out.append([b, f, d, s, left])
    with gzip.open(os.path.join(DATA, 'years_of_control.json.gz'), 'wt') as fh:
        json.dump({'columns': ['br_id', 'team', 'date', 'season', 'seasons_left_with_salary'],
                   'note': 'Seasons left = consecutive seasons from the event\'s season (the next season for an event after '
                           'the regular season, such as draft night) with a salary on file for that team. '
                           'Options are marked only for current contracts (Module 2); before then they are not known.',
                   'rows': out}, fh)
    return out


def write_report(c, coverage, teams, control):
    lines = ['tags by season:']
    for s in sorted({s for s, _ in c}):
        lines.append(f'  {s} ' + ', '.join(f'{t} {c[(s, t)]}' for t in ('two_source', 'rule_confirmed', 'reported', 'disputed', 'not_available') if c[(s, t)]))
    lines.append('coverage (Savant player-seasons with salary / without / salaries with no player-season):')
    for s, v in coverage.items():
        lines.append(f"  {s} {v['with_salary']}/{v['player_seasons']} without {v['without']} two-way {v['two_way_no_figure']} extra {v['salaries_without_player_season']}")
    cc = Counter(v['coverage'] for v in teams.values())
    lines.append(f'team-seasons: {len(teams)} {dict(cc)}')
    lines.append(f'years-of-control rows: {len(control)}')
    open(os.path.join(HERE, 'out', 'module3_report.txt'), 'w').write('\n'.join(lines))
    print('\n'.join(lines[:6] + lines[-3:]))


if __name__ == '__main__':
    main()
