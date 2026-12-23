"""outside_check.py — our salaries against Fanspo's, every night (B449). A check, never a source.

    python3 outside_check.py                 read the 30 team pages and compare
    python3 outside_check.py --cached DIR    compare with pages already saved in DIR (no reading)
    python3 outside_check.py --age           fail when the salaries are more than two days old

Adam, Dec 22 2026: "it's not crazy to check against them... we can see if our numbers are different and figure out why."
Fanspo's figures are never published, stored in git or used in a total: data/outside_check.json keeps our figure, how far
apart the two are (a band) and since when. A gap is settled by a published report or a CBA rule (reported_splits.json,
trade_bonuses.json, rulings.json), or explained in data/outside_known.json, never by copying theirs.

This season is compared to the dollar (their page carries the cap hit and the NBA player id); later seasons to the
$100,000 their table shows. Their robots.txt allows the payroll pages; read once a night, ten seconds apart. A refusal
(401, 403, 429) or a page that no longer parses ends the check for the night and is reported as 'not checked'."""
import datetime as dt
import gzip
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data', 'outside_check.json')
KNOWN = os.path.join(HERE, 'data', 'outside_known.json')
AGENT = 'salary-check/1.0 (automated; reads 30 pages a night)'
TEAMS = {'ATL': ('Hawks', 1), 'BOS': ('Celtics', 2), 'BKN': ('Nets', 3), 'CHA': ('Hornets', 4), 'CHI': ('Bulls', 5), 'CLE': ('Cavaliers', 6),
         'DAL': ('Mavericks', 7), 'DEN': ('Nuggets', 8), 'DET': ('Pistons', 9), 'GSW': ('Warriors', 10), 'HOU': ('Rockets', 11),
         'IND': ('Pacers', 12), 'LAC': ('Clippers', 13), 'LAL': ('Lakers', 14), 'MEM': ('Grizzlies', 15), 'MIA': ('Heat', 16),
         'MIL': ('Bucks', 17), 'MIN': ('Timberwolves', 18), 'NOP': ('Pelicans', 19), 'NYK': ('Knicks', 20), 'OKC': ('Thunder', 21),
         'ORL': ('Magic', 22), 'PHI': ('76ers', 23), 'PHX': ('Suns', 24), 'POR': ('Blazers', 25), 'SAC': ('Kings', 26), 'SAS': ('Spurs', 27),
         'TOR': ('Raptors', 28), 'UTA': ('Jazz', 29), 'WAS': ('Wizards', 30)}
PAYROLL = {'activeRoster': False, 'restOfSeason': False, 'deadCap': True}      # -> dead money? Two-way deals and cap holds are left out
MIN_TEAMS = 25                                           # fewer read than this is not a night's check
MIN_ROWS = 10                                            # a team page with fewer players was not read right
DOLLARS = 1_000                                          # this season: the same figure
ROUNDED = 55_000                                         # later seasons: the same once theirs is rounded to $100,000
WARN_SHARE = 0.01                                        # a gap the light counts: over 1% of the salary...
WARN_DOLLARS = 100_000                                   # ...and over $100,000


class NotChecked(Exception):
    pass


class Empty(Exception):
    """A page without its data."""


def read(team, folder, wait):
    f = os.path.join(folder, f'{team}.html')
    if not wait:
        if not os.path.exists(f):
            raise NotChecked(f'no saved page for {team}')
        with open(f, encoding='utf8') as saved:
            return saved.read()
    name, n = TEAMS[team]
    req = urllib.request.Request(f'https://fanspo.com/nba/teams/{name}/{n}/payroll', headers={'User-Agent': AGENT, 'Accept-Encoding': 'gzip'})
    for left in (2, 1, 0):                               # a slow page is asked for again; a refusal is not
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                b = r.read()
                t = (gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b).decode('utf8', 'replace')
            break
        except urllib.error.HTTPError as e:
            raise NotChecked(f'Fanspo answered {e.code} for {team}') from e
        except OSError as e:
            if not left:
                raise NotChecked(f'Fanspo could not be reached for {team} ({e})') from e
            time.sleep(3 * wait)
    os.makedirs(folder, exist_ok=True)
    with open(f, 'w', encoding='utf8') as out:
        out.write(t)
    time.sleep(wait)
    return t


def money(x):
    m = re.search(r'\$([\d.]+)([MK]?)', x)
    return round(float(m.group(1)) * {'M': 1e6, 'K': 1e3, '': 1}[m.group(2)]) if m else None


def parse(t, season):
    """-> {(nba_id, dead?): {season: (dollars, exact?)}}. Two-way contracts and cap holds are left out."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
    if not m:
        raise Empty
    state = json.loads(m.group(1))['props']['pageProps']['apolloState']
    out = {}
    for k, v in state.items():
        if k.startswith('nba_TeamPayrollPlayer:') and v.get('payrollType') in PAYROLL and v.get('capHit'):
            dead = PAYROLL[v['payrollType']]
            key = (int(v['playerId']), dead)
            if key not in out:
                out[key] = {season: (v['capHit'], True)}
    y = int(season[:4])
    for pid, row in re.findall(r'<tr data-testid="payroll-row-(\d+)"[^>]*>(.*?)</tr>', t, re.S):
        key = (int(pid), False)
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        if key in out and len(cells) >= 4:
            for i, c in enumerate(cells[4:8], 1):         # the seasons after this one
                v = money(html.unescape(re.sub(r'<[^>]+>', ' ', c)))
                if v:
                    out[key][f'{y + i}-{str(y + i + 1)[2:]}'] = (v, False)
    return out


def people(t):
    """-> {nba_id: name} on a page, for a player our files don't have."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
    return {int(v['id']): v['fullName'] for v in json.loads(m.group(1))['props']['pageProps']['apolloState'].values() if v.get('fullName') and str(v.get('id')).isdigit()}


def ours(contracts):
    """-> {team: {(nba_id, dead?): (contract, {season: row})}}"""
    out = {}
    for c in contracts:
        for s in c['seasons']:
            if c.get('nba_id') and not s['two_way']:
                out.setdefault(s['team'], {}).setdefault((int(c['nba_id']), bool(s['dead_money'])), (c, {}))[1][s['season']] = s
    return out


def band(a, b):
    g = abs(a - b) / max(a, b)
    return 'under 1%' if g < 0.01 else '1% to 5%' if g < 0.05 else 'over 5%'


def compare(contracts, theirs, season, names=None):
    """theirs: {team: parse()}. -> the report, without their figures."""
    mine, gaps, only, same, n, split = ours(contracts), [], [], 0, 0, {}
    names = {**(names or {}), **{int(c['nba_id']): c['player'] for c in contracts if c.get('nba_id')}}
    for team, rows in theirs.items():
        for key, seasons in rows.items():
            other = (key[0], not key[1])                 # a 10-day that ended is a contract to us and dead money to them
            here = mine.get(team, {})
            c, got = here.get(key) or (here.get(other) if other not in rows else None) or (None, {})
            for s, (v, exact) in seasons.items():
                a = (got.get(s) or {}).get('cap_hit')
                if a is None:
                    if v >= WARN_DOLLARS:
                        only.append({'nba_id': key[0], 'team': team, 'season': s, 'dead_money': key[1], 'player': c and c['player'] or names.get(key[0]) or f'player {key[0]}'})
                    continue
                n += 1
                ok = abs(a - v) <= (DOLLARS if exact else ROUNDED)
                same += ok
                if not key[1]:
                    split.setdefault(c.get('br_id'), []).append(ok)
                if not ok:
                    gaps.append({'player': c['player'], 'nba_id': key[0], 'br_id': c.get('br_id'), 'team': team, 'season': s, 'ours': a,
                                 'we_are': 'higher' if a > v else 'lower', 'apart': band(a, v), 'dead_money': key[1],
                                 'estimate': bool((got[s].get('detail') or {}).get('split_estimated')),
                                 'counts': abs(a - v) > WARN_DOLLARS and abs(a - v) / max(a, v) > WARN_SHARE})
    extra = [{'player': c['player'], 'nba_id': key[0], 'team': team, 'season': season, 'dead_money': key[1]}
             for team, mine_ in mine.items() if team in theirs for key, (c, got) in mine_.items()
             if ((got.get(season) or {}).get('cap_hit') or 0) >= WARN_DOLLARS and not any(season in theirs[team].get((key[0], d), {}) for d in (True, False))]
    return {'compared': n, 'same': same, 'gaps': gaps, 'not_on_ours': only, 'only_on_ours': extra,
            'same_split': sorted(k for k, v in split.items() if k and len(v) > 1 and all(v))}


def carry(rep, last):
    """A team not read tonight keeps last night's gaps, so none closes by itself."""
    rep['gaps'] += [{k: v for k, v in g.items() if k not in ('why', 'state')} for g in (last or {}).get('gaps', []) if g['team'] in rep['teams_not_read']]
    return rep


def with_history(rep, last, known, today):
    """Adds since when each gap has been open, and its explanation where one is on file and our figure is the one explained."""
    seen = {(g['nba_id'], g['season'], g['dead_money']): g for g in (last or {}).get('gaps', [])}
    why = {(k['nba_id'], s, bool(k.get('dead_money'))): (k, v) for k in known['gaps'] for s, v in k['ours'].items()}
    for g in rep['gaps']:
        key = (g['nba_id'], g['season'], g['dead_money'])
        g['since'] = seen[key]['since'] if key in seen and seen[key]['ours'] == g['ours'] else today
        k = why.get(key)
        if k and k[1] == g['ours']:
            g['why'], g['state'] = k[0]['why'], k[0]['state']
        elif g.get('estimate'):                          # readers already see that this split is an estimate
            g['why'], g['state'] = 'only the total has been reported; both sites estimate the years', 'estimate'
    listed = {(k['nba_id'], k['team'], k['season']): k['why'] for k in known.get('listed', [])}
    for g in rep.get('not_on_ours', []) + rep.get('only_on_ours', []):
        if (g['nba_id'], g['team'], g['season']) in listed:
            g['why'] = listed[(g['nba_id'], g['team'], g['season'])]
    rep['open'] = sorted({g['player'] for g in rep['gaps'] if g['counts'] and not g.get('why')}
                         | {g['player'] for g in rep.get('not_on_ours', []) + rep.get('only_on_ours', []) if not g.get('why')})
    return rep


def light(rep):
    """(state, line) for the Control Room."""
    if rep.get('not_checked'):
        return 'warning', f"outside check: not done tonight ({rep['not_checked']})"
    line = f"{rep['same']} of {rep['compared']} salaries match Fanspo" + (f" ({', '.join(rep['teams_not_read'])} not read)" if rep.get('teams_not_read') else '')
    if rep['open']:
        return 'warning', f"{line}; {len(rep['open'])} to look up: {', '.join(rep['open'][:6])}" + (' and more' if len(rep['open']) > 6 else '')
    return 'success', line + '; every gap is explained'


def age(cur, today):
    """Days since the salaries were last refreshed; over two means the Mac's nightly run has stopped."""
    return (today - dt.date.fromisoformat(cur['as_of'])).days


def main():
    if '--age' in sys.argv:
        d = age(json.load(open(os.path.join(HERE, 'data', 'contracts_current.json'))), dt.date.today())
        print(f'the salaries are {d} days old')
        sys.exit(f'::error::the Contract tab has not refreshed for {d} days' if d > 2 else 0)
    cached = sys.argv[sys.argv.index('--cached') + 1] if '--cached' in sys.argv else None
    folder = cached or os.path.join(HERE, 'out', 'outside')
    cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))
    last = json.load(open(OUT)) if os.path.exists(OUT) else None
    today = dt.date.today().isoformat()
    try:
        known = json.load(open(KNOWN))
        same_man = {int(k): v for k, v in known.get('same_person', {}).items()}   # their number for a player -> the NBA's
        theirs, names, again = {}, {}, list(TEAMS)
        for turn in range(1 if cached else 3):            # their site can serve a page without its data for a minute: asked again last
            todo, again = again, []
            for t in todo:
                try:
                    page = read(t, folder, 0 if cached else 10)
                    got = {(same_man.get(i, i), dead): v for (i, dead), v in parse(page, cur['season']).items()}
                    names.update(people(page))
                except Empty:
                    got = {}
                if sum(not dead for _, dead in got) < MIN_ROWS:
                    again.append(t)
                else:
                    theirs[t] = got
            if not again:
                break
            time.sleep(0 if cached else 60)
        if len(theirs) < MIN_TEAMS:
            raise NotChecked(f"{len(again)} team pages came without their payroll: {', '.join(again)}")
        rep = {**compare(cur['contracts'], theirs, cur['season'], names), 'teams_not_read': again}
        rep = with_history(carry(rep, last), last, known, today)
        rep = {'note': 'Our salaries against Fanspo (outside_check.py, B449): a check, never a source. Their figures are not kept.',
               'checked': today, **rep}
        json.dump(rep, open(OUT, 'w'), indent=1, ensure_ascii=False)
    except (NotChecked, KeyError, ValueError) as e:       # the last good report stays on file
        rep = {'not_checked': str(e)}
    print('\t'.join(light(rep)))


if __name__ == '__main__':
    main()
