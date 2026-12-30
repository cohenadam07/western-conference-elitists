"""trade_list.py: which NBA trades are official and which are only agreed, from Hoops Rumors' running list of the season (B647).

ESPN moves players on its rosters when a trade is reported. Anthony Davis was on Golden State's page on Dec 30 2026 while the trade was
still "TBD", so contracts and GM Savant were right to keep the old teams, and teams_agree.py would have gone red on the third day for it.
The list links every player to his Basketball-Reference page and prints a trade that is not official yet in italics, under "TBD" or the
day it was agreed. Read here only for that and for the link to the story: no pick, term or number is taken from it."""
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


def plain(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', s)).split())


def read(page):
    """The page's trades, newest first: [{'day': 'December 16' or 'TBD', 'official': bool, 'url': story, 'to': {team: {br ids}}}]."""
    out = []
    for head, url, body in HEAD.findall(page):
        day = plain(head)
        if not re.fullmatch(r'TBD|[A-Z][a-z]+ \d{1,2}', day):
            continue
        to, italic = {}, False
        for li in re.findall(r'<li[^>]*>(.*?)</li>', body, re.S):
            m = re.match(r'(Trail Blazers|\w+) (to )?acquire\b', plain(li))
            if m and m.group(1) in TEAMS:
                to[TEAMS[m.group(1)]] = set(re.findall(r'basketball-reference\.com/players/[a-z]/([a-z0-9]+)\.html', li))
                italic = italic or bool(m.group(2)) or bool(re.match(r'\s*<(?:em|i)>', li))
        if to:
            out.append({'day': day, 'official': day != 'TBD' and not italic, 'url': url, 'to': to})
    if not out:
        raise ValueError('no trade could be read from the trade list')
    return out


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; transactions-check/1.0)'}), timeout=40) as r:
        return r.read().decode('utf-8', 'replace')


def current():
    """The season's list, found by its link on the front page: its address changes every season."""
    m = LIST.search(fetch(HOME))
    if not m:
        raise ValueError('no link to the trade list')
    return read(fetch(m.group(0)))


def explain(diffs, trades, br):
    """Each difference with what the list says of his newest trade to the team he is on. br: {nba_id: Basketball-Reference id}."""
    out = []
    for d in diffs:
        t = next((t for t in trades if br.get(d['nba_id']) in t['to'].get(d['team'], ())), None)
        out.append({**d, **({} if t is None else {'trade': 'official' if t['official'] else 'agreed', 'story': t['url']})})
    return out
