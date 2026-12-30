"""
fo_news.py: a GM hired or fired, from the headlines, within hours (B459, Dec 22 2026).

The refresh learned of a front-office change only from ESPN's transactions list, which can trail the news by days, and its
headline check read "fired" but not "fire" or "firing". The Bucks fired Jon Horst on Dec 22, 2026; the page still had him in
charge. This reads the outlets' public feeds every two hours (gm-front-office.yml) and keeps what it finds in fo_news.json:
the team, the person, the day, and each headline with its link. Nothing else of a feed is kept.

A change counts once two outlets report it (counted()); gm_update.py then closes or opens the tenure. One outlet alone waits.
  leaves   the headline names the team, says he is out, and names the man on file as running it
  starts   the headline names the team, the job and the person hired for it
Headlines that ask, guess or look ahead (could, candidates, expected, a question mark) and jobs under the head's are skipped.

    python3 fo_news.py            # reads the feeds -> fo_news.json; prints "state<TAB>detail" for the Control Room
"""
import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import unicodedata
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'fo_news.json')
INDEX = os.path.join(HERE, '..', '..', '..', 'public', 'gms', 'index.json.gz')
FEEDS = [('Hoops Rumors', 'https://www.hoopsrumors.com/feed'), ('ESPN', 'https://www.espn.com/espn/rss/nba/news'),
         ('RealGM', 'https://basketball.realgm.com/rss/wiretap/0/0.xml'), ('Yahoo Sports', 'https://sports.yahoo.com/nba/rss.xml'),
         ('CBS Sports', 'https://www.cbssports.com/rss/headlines/nba/')]
AGENT = 'WCEHoopsNewsBot/1.0 (+https://wcehoops.com)'
NEED = 2                      # outlets that must report a change before it counts
SAME = 4                      # days apart two outlets' reports of one change can be
WAIT_H = 48                   # hours one outlet's report may stand alone before the light goes amber
TEAMS = {'ATL': 'hawks', 'BOS': 'celtics', 'BRK': 'nets', 'CHI': 'bulls', 'CHO': 'hornets', 'CLE': 'cavaliers|cavs', 'DAL': 'mavericks|mavs', 'DEN': 'nuggets',
         'DET': 'pistons', 'GSW': 'warriors', 'HOU': 'rockets', 'IND': 'pacers', 'LAC': 'clippers', 'LAL': 'lakers', 'MEM': 'grizzlies', 'MIA': 'heat',
         'MIL': 'bucks', 'MIN': 'timberwolves|wolves', 'NOP': 'pelicans|pels', 'NYK': 'knicks', 'OKC': 'thunder', 'ORL': 'magic', 'PHI': '76ers|sixers', 'PHO': 'suns',
         'POR': 'trail blazers|blazers', 'SAC': 'kings', 'SAS': 'spurs', 'TOR': 'raptors', 'UTA': 'jazz', 'WAS': 'wizards'}
JOB = r"(?:general manager|gm|president of basketball(?: operations)?|(?:lead|head) (?:of basketball operations|executive)|basketball operations president|team president|president)"
GUESS = re.compile(r"\?|\b(?:could|may|might|should|would|will|expected|considering|weighing|evaluat\w*|candidates?|interview\w*|search\w*|if|why|how|odds|notes|rumou?rs?|"
                   r"assistant|associate|vice|wnba|g league|coach\w*|not|deny|denies|won't|shortlist|finalists?|former|ex-gm|ex)\b", re.I)
OUT_BEFORE = r"(?:fire[sd]?|firing|dismiss(?:es|ed|ing)?|reliev(?:e|es|ed|ing)|oust(?:s|ed|ing)?|part(?:s|ed|ing)? ways with|mov(?:e|es|ed|ing) on from|let(?:s|ting)? go(?: of)?)"
OUT_AFTER = r"(?:(?:is |was |has been |being |reportedly )*(?:fired|dismissed|relieved|ousted|let go|out as)|step(?:s|ped|ping)? down|resign(?:s|ed|ing)?)"
IN = r"(?:hir(?:e|es|ed|ing)|nam(?:e|es|ed|ing)|promot(?:e|es|ed|ing)|appoint(?:s|ed|ing)?|tab(?:s|bed|bing)?)"
PERSON = r"((?:[A-Z][\w.'’-]*)(?: (?!(?:As|To|New|Interim|Acting|General|President|GM|Head|Lead|Their|Next|Its)\b)(?:[A-Z][\w.'’-]*)){1,3})"


def norm(s):
    s = unicodedata.normalize('NFD', s)
    return re.sub(r'[^a-z ]', '', ''.join(c for c in s if not unicodedata.combining(c)).lower().replace('-', ' ')).strip()


def last_name(person):
    w = [x for x in norm(person).split() if x not in ('jr', 'sr', 'ii', 'iii', 'iv')]
    return w[-1]


def read(title, heads):
    """What a headline reports: {team, person, kind} or None. heads: {team: [the people in charge now]}."""
    t = re.sub(r'\s+', ' ', html.unescape(title)).strip()
    if GUESS.search(t):
        return None
    teams = [f for f, w in TEAMS.items() if re.search(rf'\b(?:{w})\b', t, re.I)]
    if len(teams) != 1:
        return None                                   # two teams: a hire away from one of them, which the headline leaves unclear
    team, n = teams[0], norm(t)
    for who in heads.get(team, []):
        ln = re.escape(last_name(who))
        if re.search(rf'\b{OUT_BEFORE}(?: \w+){{0,8}}? {ln}\b', n) or re.search(rf'\b{ln}(?: as {JOB})? {OUT_AFTER}\b(?! back)', n):
            return {'team': team, 'person': who, 'kind': 'leaves'}
    m = re.search(rf'\b(?i:{IN})(?: (?i:veteran|longtime|executive|exec))* {PERSON}', t)
    if m and re.search(rf'\b{JOB}\b', norm(t[m.end():])):
        who = m.group(1)
        if norm(who) not in {norm(x) for x in heads.get(team, [])}:
            return {'team': team, 'person': who, 'kind': 'starts'}
    return None


def add(found, items, heads):
    """Puts the headlines' changes into found, in place; -> how many reports were new. items: [{outlet, title, url, at}]."""
    new = 0
    for x in items:
        r = read(x['title'], heads)
        if not r:
            continue
        day = x['at'].astimezone(ZoneInfo('America/New_York')).date()
        rec = next((f for f in found if f['team'] == r['team'] and f['kind'] == r['kind'] and norm(f['person']) == norm(r['person'])
                    and abs((dt.date.fromisoformat(f['date']) - day).days) <= SAME), None)
        if not rec:
            rec = {**r, 'date': day.isoformat(), 'reports': []}
            found.append(rec)
        if x['outlet'] in {q['outlet'] for q in rec['reports']}:
            continue
        rec['reports'].append({'outlet': x['outlet'], 'title': html.unescape(x['title']).strip(), 'url': x['url'], 'at': x['at'].astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
        rec['date'] = min(rec['date'], day.isoformat())
        new += 1
    found.sort(key=lambda f: (f['date'], f['team'], f['kind'], f['person']))
    return new


def counted(found, asof=None):
    """The changes two outlets agree on, up to a day."""
    return [f for f in found if len({q['outlet'] for q in f['reports']}) >= NEED and (asof is None or f['date'] <= asof)]


def load():
    if not os.path.exists(FILE):
        return []
    with open(FILE) as f:
        return json.load(f)['changes']


def save(found):
    with open(FILE, 'w') as f:
        json.dump({'note': f'Front-office changes from the outlets\' headlines (fo_news.py, B459). One counts once {NEED} outlets report it. Headlines and links only.', 'changes': found},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')


def parse(outlet, xml):
    """An RSS feed's items."""
    out = []
    for it in re.findall(r'<item\b[^>]*>(.*?)</item>', xml, re.S):
        get = lambda tag: re.sub(r'^<!\[CDATA\[(.*)\]\]>$', r'\1', (re.search(rf'<{tag}\b[^>]*>(.*?)</{tag}>', it, re.S) or [None, ''])[1].strip(), flags=re.S).strip()
        try:
            at = email.utils.parsedate_to_datetime(get('pubDate'))
        except (TypeError, ValueError):
            continue
        out.append({'outlet': outlet, 'title': get('title'), 'url': html.unescape(get('link')), 'at': at if at.tzinfo else at.replace(tzinfo=dt.timezone.utc)})
    return out


def in_charge(index=INDEX):
    """{team: the people running it}, from the page on the site."""
    import gzip
    out = {}
    for p in json.load(gzip.open(index))['people']:
        for s in p['spells']:
            if s['active']:
                out.setdefault(s['team'], []).append(p['name'])
    return out


def main():
    heads, found, read_ok, failed = in_charge(), load(), [], []
    if len(heads) < 28:
        raise SystemExit(f'only {len(heads)} teams have someone in charge on the page: wrong file?')
    new = 0
    for outlet, url in FEEDS:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENT}), timeout=20) as r:
                items = parse(outlet, r.read().decode('utf8', 'replace'))
        except (OSError, ValueError) as e:
            items = []
            print(f'{outlet}: {e}')
        (read_ok if items else failed).append(outlet)
        new += add(found, items, heads)
    if new:
        save(found)
    now = dt.datetime.now(dt.timezone.utc)
    alone = [f for f in found if len({q['outlet'] for q in f['reports']}) < NEED
             and dt.timedelta(hours=WAIT_H) < now - dt.datetime.fromisoformat(f['reports'][0]['at'].replace('Z', '+00:00')) < dt.timedelta(days=14)]
    say = lambda f: f"{f['person']} ({f['team']}, {'out' if f['kind'] == 'leaves' else 'in'})"
    if len(read_ok) < NEED:
        print(f'failure\tonly {len(read_ok)} of {len(FEEDS)} feeds could be read ({", ".join(failed)} failed): no change can be confirmed')
        sys.exit(1)
    detail = f'{len(read_ok)} of {len(FEEDS)} feeds read, {new} new report(s)' + (f"; not read: {', '.join(failed)}" if failed else '')
    if alone:
        print(f"warning\tone outlet only for over {WAIT_H} hours: {'; '.join(map(say, alone))}. {detail}")
    else:
        print(f'success\t{detail}')


if __name__ == '__main__':
    main()
