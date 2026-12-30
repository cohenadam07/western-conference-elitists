"""trade_list.py: which NBA trades are official and which are only agreed, from Hoops Rumors' running list of the season (B647).

ESPN moves players on its rosters when a trade is reported. Anthony Davis was on Golden State's page on Dec 30 2026 while the trade was
still "TBD", so contracts and GM Savant were right to keep the old teams, and teams_agree.py would have gone red on the third day for it.
The list links every player to his Basketball-Reference page and prints a trade that is not official yet in italics, under "TBD" or the
day it was agreed. Read here only for that, for the link to the story, and for how many picks each team got by year and round, which is
compared with GM Savant's ledger (pick_gaps, B653): Basketball-Reference had left the picks out of trades since June and nothing said so.
Whose pick it is and on what conditions needs reading; nothing from the list is entered anywhere by itself."""
import collections
import datetime as dt
import html
import re
import urllib.request

HOME = 'https://www.hoopsrumors.com/'
LIST = re.compile(r'https://www\.hoopsrumors\.com/\d{4}/\d{2}/(?:\d{4}-\d{2}-in-season-nba-trades|\d{4}-nba-offseason-trades)\.html')
TEAMS = {'Hawks': 'ATL', 'Celtics': 'BOS', 'Nets': 'BKN', 'Bulls': 'CHI', 'Hornets': 'CHA', 'Cavaliers': 'CLE', 'Mavericks': 'DAL', 'Nuggets': 'DEN', 'Pistons': 'DET',
         'Warriors': 'GSW', 'Rockets': 'HOU', 'Pacers': 'IND', 'Clippers': 'LAC', 'Lakers': 'LAL', 'Grizzlies': 'MEM', 'Heat': 'MIA', 'Bucks': 'MIL', 'Timberwolves': 'MIN',
         'Pelicans': 'NOP', 'Knicks': 'NYK', 'Thunder': 'OKC', 'Magic': 'ORL', 'Sixers': 'PHI', 'Suns': 'PHX', 'Trail Blazers': 'POR', 'Kings': 'SAC', 'Spurs': 'SAS',
         'Raptors': 'TOR', 'Jazz': 'UTA', 'Wizards': 'WAS'}
HEAD = re.compile(r'<p[^>]*>((?:(?!</p>).)*?<a[^>]+href="([^"]+)"[^>]*>(?:(?!</p>).)*?)</p>\s*<ul[^>]*>(.*?)</ul>', re.S)


MONTHS = {m: i + 1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
PICK = r'(\d{4}) (?:(first|second)-round )?pick'
SWAP = re.compile(rf'the right to swap .*?{PICK}\s* for .*?{PICK}(?:\s* or the (?:most|least) favorable of [^;]*?{PICK})?')
BR = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
# {(day, team): why}: a difference in picks that was looked up and is only the list's wording. Nothing goes in without its reason.
WORDING = {}


def plain(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', s)).split())


def day_of(day, address):
    """'December 16' as a date: the list's own address says which season or summer it covers."""
    if day == 'TBD':
        return None
    month, n = day.split()
    y = re.search(r'/(\d{4})(-\d{2}-in-season|-nba-offseason)-', address)
    return dt.date(int(y.group(1)) + (y.group(2) != '-nba-offseason' and MONTHS[month] < 7), MONTHS[month], int(n)).isoformat()


def picks(text):
    """{(year, round): how many picks or rights to swap} in what one team acquired. "Either A's or B's 2029 first-round pick" is one, and
    a pick already used ("the No. 35 pick in the 2026 draft") is none. The round is 0 where the list leaves it out."""
    n = collections.Counter()
    rnd = {'first': 1, 'second': 2, None: 0}

    def one(m):
        n[(int(m.group(1)), rnd[m.group(2)])] += 1
        return ' '
    text = re.sub(PICK, one, SWAP.sub(one, re.sub(r'\([^)]*\)', '', text.split(' Note:')[0])))
    return n


def read(page, address):
    """The page's trades, newest first: [{'day': 'December 16' or 'TBD', 'date', 'official': bool, 'url': story, 'to': {team: {br ids}}, 'picks': {team: picks()}}]."""
    out = []
    for head, url, body in HEAD.findall(page):
        day = plain(head)
        if not re.fullmatch(r'TBD|[A-Z][a-z]+ \d{1,2}', day):
            continue
        to, got, italic = {}, {}, False
        for li in re.findall(r'<li[^>]*>(.*?)</li>', body, re.S):
            m = re.match(r'(Trail Blazers|\w+) (to )?acquire\b', plain(li))
            if m and m.group(1) in TEAMS:
                got[TEAMS[m.group(1)]] = picks(plain(li))
                to[TEAMS[m.group(1)]] = set(re.findall(r'basketball-reference\.com/players/[a-z]/([a-z0-9]+)\.html', li))
                italic = italic or bool(m.group(2)) or bool(re.match(r'\s*<(?:em|i)>', li))
        if to:
            out.append({'day': day, 'date': day_of(day, address), 'official': day != 'TBD' and not italic, 'url': url, 'to': to, 'picks': got})
    if not out:
        raise ValueError('no trade could be read from the trade list')
    return out


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; transactions-check/1.0)'}), timeout=40) as r:
        return r.read().decode('utf-8', 'replace')


def lists():
    """[this season's trades, the trades of each list it links to (last summer's and last season's)]. It is found by its link on the
    front page: its address changes every season."""
    m = LIST.search(fetch(HOME))
    if not m:
        raise ValueError('no link to the trade list')
    page = fetch(m.group(0))
    older = [a for a in dict.fromkeys(x.group(0) for x in LIST.finditer(page)) if a != m.group(0)]
    return [read(page, m.group(0))] + [read(fetch(a), a) for a in older]


def ours(events):
    """{(date, team): {(year, round): picks and rights to swap that reached it by trade that day}} from GM Savant's ledger. A pick that
    came with a right to take another of that year and round instead ("either Houston's or Atlanta's") is one, as on the list."""
    out = {}
    for e in events:
        if e.get('kind') != 'trade' or not e.get('date'):
            continue
        for t in (e.get('from'), e.get('to')):
            if t and len(t) == 3:
                out.setdefault((e['date'], BR.get(t, t)), {'pick': collections.Counter(), 'swap': collections.Counter()})
        a = e['asset'].split(':')
        num = lambda x: int(x) if x.isdigit() else 0  # noqa: E731 - a pick whose year or round nobody reported
        if a[0] in ('pick', 'swap') and len(e.get('to') or '') == 3:
            out[(e['date'], BR.get(e['to'], e['to']))][a[0]][(num(a[1]), num(a[2]))] += 1
    return {k: v['pick'] + collections.Counter({p: n for p, n in v['swap'].items() if p not in v['pick']}) for k, v in out.items()}


def pick_gaps(trades, events):
    """Where the list's official trades and GM Savant's differ in how many picks a team got, by year and round, or where GM Savant has no
    trade at all: [{'date', 'team', 'missing': [[year, round]], 'extra': [...], 'no_trade': bool, 'story'}]. A team's trades of one day and
    the next are added up, so a trade kept as two, or a draft-night trade dated a day apart, compares the same."""
    have, want = ours(events), {}
    for t in trades:
        for team in t['picks'] if t['official'] else ():
            want.setdefault(team, []).append((t['date'], t['picks'][team], t['url']))
    near = lambda a, b: abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days) <= 1  # noqa: E731
    out = []
    for team, rows in sorted(want.items()):
        groups = []
        for row in sorted(rows, key=lambda x: x[0]):
            if groups and near(groups[-1][-1][0], row[0]):
                groups[-1].append(row)
            else:
                groups.append([row])
        for g in groups:
            mine = [d for d, t in have if t == team and any(near(d, x[0]) for x in g)]
            a, b = sum((x[1] for x in g), collections.Counter()), sum((have[(d, team)] for d in mine), collections.Counter())
            for y in [y for y, r in a if r == 0]:                 # "a 2031 pick", its round left out
                same = next((x for x in b if x[0] == y and b[x] > a[x]), None)
                if same:
                    a[same] += a.pop((y, 0))
            missing, extra = sorted((a - b).elements()), sorted((b - a).elements())
            if (missing or extra or not mine) and (g[0][0], team) not in WORDING:
                out.append({'date': g[0][0], 'team': team, 'missing': [list(x) for x in missing], 'extra': [list(x) for x in extra], 'no_trade': not mine,
                            'story': ' '.join(dict.fromkeys(x[2] for x in g))})
    return sorted(out, key=lambda x: (x['date'], x['team']))


def explain(diffs, trades, br):
    """Each difference with what the list says of his newest trade to the team he is on. br: {nba_id: Basketball-Reference id}."""
    out = []
    for d in diffs:
        t = next((t for t in trades if br.get(d['nba_id']) in t['to'].get(d['team'], ())), None)
        out.append({**d, **({} if t is None else {'trade': 'official' if t['official'] else 'agreed', 'story': t['url']})})
    return out
