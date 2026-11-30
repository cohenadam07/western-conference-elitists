"""Module 0 source test: 40 players across ESPN core API, Basketball-Reference, Patricia Bender,
ShamSports. Polite: one process, per-host spacing, every page cached on disk (fetch.py), no retries
around a block. Writes facts only to results.json (numbers + the URL each came from)."""
import html as H
import json
import os
import re
import sys
import unicodedata

import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), '..', '..', '..', 'pipeline', 'basketball', 'contracts'))
from diskguard import guard  # noqa: E402
from fetch import get

OUT = os.path.join(os.getcwd(), 'results.json')
BLOCKED = set()
# ESPN's search misses these: accented name (Pöltl -> 'Jakob Poeltl') and a non-NBA league tag (Šarić, uid l:53).
ESPN_ID = {'saricda01': '3032978', 'poeltja01': '3134908'}

PLAYERS = [  # name, BR id, case
    ('Stephen Curry', 'curryst01', 'max'), ('Nikola Jokić', 'jokicni01', 'max'),
    ('Shai Gilgeous-Alexander', 'gilgesh01', 'extension not started'), ('Jayson Tatum', 'tatumja01', 'max'),
    ('Victor Wembanyama', 'wembavi01', 'rookie scale'), ('Cooper Flagg', 'flaggco01', 'rookie scale'),
    ('Chet Holmgren', 'holmgch01', 'rookie-scale extension'), ('Paolo Banchero', 'banchpa01', 'rookie-scale extension'),
    ('Jalen Williams', 'willija06', 'rookie-scale extension'), ('Mikal Bridges', 'bridgmi01', 'veteran extension'),
    ('Devin Booker', 'bookede01', 'extension not started'), ('Jaren Jackson Jr.', 'jacksja02', 'mid-season trade'),
    ('James Harden', 'hardeja01', 'mid-season trade'), ('Darius Garland', 'garlada01', 'mid-season trade'),
    ('Damian Lillard', 'lillada01', 'waived, dead money (stretch)'), ('Deandre Ayton', 'aytonde01', 'waived, dead money (buyout)'),
    ('Jordan Clarkson', 'clarkjo01', 'waived, dead money'), ('Pat Spencer', 'spencpa01', 'two-way converted'),
    ('Daniss Jenkins', 'jenkida01', 'two-way converted'), ('Zack Austin', 'austiza01', 'two-way'),
    ('Russell Westbrook', 'westbru01', 'minimum'), ('Dario Šarić', 'saricda01', 'mid-season trade, accent'),
    ('Jimmy Butler III', 'butleji01', 'suffix'), ('Ronald Holland II', 'hollaro01', 'suffix, rookie scale'),
    ('Kevin Durant', 'duranke01', 'veteran'), ('LeBron James', 'jamesle01', 'veteran, long history'),
    ('Jakob Pöltl', 'poeltja01', 'accent, veteran extension'), ('Herbert Jones', 'joneshe01', 'name variant'),
    ('Dylan Harper', 'harpedy01', 'rookie scale'), ('Labaron Philon Jr.', 'philola01', '2026 draft class'),
    ('Michael Jordan', 'jordami01', 'retired 1990s'), ('Hakeem Olajuwon', 'olajuha01', 'retired 1990s'),
    ('John Stockton', 'stockjo01', 'retired 1990s'), ('Mario Elie', 'eliema01', 'retired 1990s role player'),
    ("Shaquille O'Neal", 'onealsh01', 'retired 1990s-2000s'), ('Kobe Bryant', 'bryanko01', 'retired 2000s'),
    ('Ben Wallace', 'wallabe01', 'retired 2000s, undrafted'), ('Tim Duncan', 'duncati01', 'retired 2000s-2010s'),
    ('Dirk Nowitzki', 'nowitdi01', 'retired 2010s'), ('Kyle Korver', 'korveky01', 'retired 2010s role player'),
]


def norm(s):
    s = unicodedata.normalize('NFD', H.unescape(s or '').lower())
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    s = re.sub(r"[.'’]", '', s)
    s = re.sub(r'\s+(jr|sr|ii|iii|iv)$', '', s.strip())
    return re.sub(r'\s+', ' ', s)


def money(s):
    m = re.search(r'\$([\d,]+)', s or '')
    return int(m.group(1).replace(',', '')) if m else None


def fetch(url, delay):
    host = url.split('/')[2]
    if host in BLOCKED:
        return None
    c, b = get(url, delay=delay)
    if c in (401, 402, 403, 429):
        BLOCKED.add(host)
        print(f'  !! {host} answered {c}; stopping that host', flush=True)
        return None
    return b if c == 200 else None


def season_of_end(y):
    y = int(y)
    return f'{y-1}-{str(y)[2:]}'


# ---------- ESPN core API ----------
def espn_id(name):
    import urllib.parse
    q = urllib.parse.quote(name)
    b = fetch(f'https://site.web.api.espn.com/apis/search/v2?query={q}&limit=5', 4)
    if not b:
        return None
    for r in json.loads(b).get('results', []):
        if r.get('type') != 'player':
            continue
        for x in r.get('contents', []):
            if '~l:46~' in (x.get('uid') or '') and norm(x.get('displayName')) == norm(name):
                return x['uid'].split('~a:')[1]
    for r in json.loads(b).get('results', []):   # fallback: first NBA player hit
        if r.get('type') == 'player':
            for x in r.get('contents', []):
                if '~l:46~' in (x.get('uid') or ''):
                    return x['uid'].split('~a:')[1]
    return None


def espn(aid):
    base = f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{aid}/contracts'
    b = fetch(base + '?limit=50', 4)
    if not b:
        return {}
    out = {}
    for it in json.loads(b).get('items', []):
        ref = it['$ref'].replace('http://', 'https://')
        yr = re.search(r'/contracts/(\d{4})', ref).group(1)
        b2 = fetch(ref, 4)
        if not b2:
            continue
        d = json.loads(b2)
        team = re.search(r'/teams/(\d+)', (d.get('team') or {}).get('$ref', ''))
        out[season_of_end(yr)] = {
            'salary': d.get('salary'), 'team_espn': team.group(1) if team else None,
            'incoming': d.get('incomingTradeValue'), 'outgoing': d.get('outgoingTradeValue'),
            'option': d.get('optionType'), 'bird': d.get('birdStatus'),
            'kicker': (d.get('tradeKicker') or {}).get('percentage') if (d.get('tradeKicker') or {}).get('active') else 0,
            'poison_pill': (d.get('poisonPillProvision') or {}).get('active'),
            'base_year': (d.get('baseYearCompensation') or {}).get('active'),
            'min_exception': d.get('minimumSalaryException'), 'trade_restriction': d.get('tradeRestriction'),
            'years_remaining': d.get('yearsRemaining'), 'salary_remaining': d.get('salaryRemaining'),
            'fields': sorted(d.keys()), 'url': ref.split('?')[0],
        }
    return out


# ---------- Basketball-Reference ----------
def cells(row):
    return [(re.search(r'class="([^"]*)"', a or '') or [None, ''])[1] if False else a
            for a in re.findall(r'<t[hd]([^>]*)>(.*?)</t[hd]>', row, re.S)]


def br(brid):
    url = f'https://www.basketball-reference.com/players/{brid[0]}/{brid}.html'
    b = fetch(url, 4)
    if not b:
        return {}
    t = b.decode('utf8', 'replace').replace('<!--', '').replace('-->', '')
    res = {'url': url, 'salaries': {}, 'contract': {}, 'notes': ''}
    i = t.find('id="all_salaries"')
    if i >= 0:
        seg = t[i:t.find('</table>', i)]
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', seg, re.S):
            cs = [H.unescape(re.sub('<[^>]+>', '', x)).strip() for _, x in re.findall(r'<t[hd]([^>]*)>(.*?)</t[hd]>', row, re.S)]
            if len(cs) >= 4 and re.match(r'\d{4}-\d{2}', cs[0]):
                res['salaries'].setdefault(cs[0], []).append({'team': cs[1], 'salary': money(cs[3]), 'raw': cs[3][:20]})
    j = t.find('id="all_contract')
    if j >= 0:
        seg = t[j:t.find('</table>', j)]
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', seg, re.S)
        if rows:
            head = [H.unescape(re.sub('<[^>]+>', '', x)).strip() for _, x in re.findall(r'<t[hd]([^>]*)>(.*?)</t[hd]>', rows[0], re.S)]
            for row in rows[1:]:
                cs = re.findall(r'<t[hd]([^>]*)>(.*?)</t[hd]>', row, re.S)
                for k, (attr, x) in enumerate(cs[1:], 1):
                    if k < len(head) and money(x):
                        cls = re.search(r'class="([^"]*)"', attr)
                        res['contract'][head[k]] = {'salary': money(x), 'class': cls.group(1) if cls else ''}
        k2 = t.find('</table>', j)
        foot = re.search(r'<div class="footer[^"]*"[^>]*>(.*?)</div>', t[k2:k2 + 3000], re.S)
        if foot:
            res['notes'] = re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', ' ', foot.group(1)))).strip()[:400]
    return res


# ---------- Patricia Bender ----------
BENDER = {}


def bender_all():
    import bender
    for f in bender.FILES:
        BENDER[bender.season(f)] = bender.parse(f, norm)
    return


def _old_bender_all():
    files = ['89'] + [f'{y:02d}' for y in list(range(91, 100)) + list(range(0, 17))]
    for f in files:
        url = f'https://www.eskimo.com/~pbender/misc/salaries{f}.txt'
        b = fetch(url, 6)
        if not b:
            continue
        t = b.decode('latin1')
        title = re.search(r'(\d{4})-(\d{4}) NBA Salaries', t)
        label = f'{title.group(1)}-{title.group(2)[2:]}' if title else f
        team = None
        for line in t.splitlines():
            m = re.match(r'^(\S[A-Za-z .\'0-9-]+?) \.+ Total \$', line)
            if m:
                team = m.group(1).strip()
                continue
            m = re.match(r'^  ([^.$]+?) \.+\s+\$([\d,]+)\s*(.*)$', line)
            if m and team:
                BENDER.setdefault(label, {}).setdefault(norm(m.group(1)), []).append(
                    {'team': team, 'salary': int(m.group(2).replace(',', '')), 'note': m.group(3).strip()[:60], 'url': url})


# ---------- ShamSports (current season) ----------
SHAM = {}


def sham_all():
    b = fetch('https://www.shamsports.com/salaries', 6)
    if not b:
        return
    teams = sorted(set(re.findall(r'https://www\.shamsports\.com/salaries/([a-z-]+-[a-z0-9-]+)/', b.decode('utf8', 'replace'))))
    for slug in teams:
        url = f'https://www.shamsports.com/salaries/{slug}/'
        b = fetch(url, 6)
        if not b:
            continue
        t = b.decode('utf8', 'replace')
        head = re.findall(r'<th[^>]*>(\d{4}/\d{2})</th>', t)
        for row, note in re.findall(r'<tr class="contractRow[^"]*"[^>]*>(.*?)</tr>\s*<tr class="contractNote"[^>]*>(.*?)</tr>', t, re.S):
            nm = re.search(r'<th[^>]*>(?:<a[^>]*>)?(.*?)<', row, re.S)
            vals = re.findall(r'<td([^>]*)>(.*?)</td>', row, re.S)
            yrs = {}
            for k, (attr, v) in enumerate(vals[:len(head)]):
                if money(v):
                    cls = re.search(r'class="([^"]*)"', attr)
                    yrs[head[k].replace('/', '-20')[:4] + '-' + head[k][-2:]] = {'salary': money(v), 'class': cls.group(1) if cls else ''}
            SHAM.setdefault(norm(nm.group(1) if nm else ''), []).append({
                'team': slug, 'years': yrs, 'note': re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', ' ', note))).strip()[:300], 'url': url})


def main():
    guard(__file__.split('/')[-1])
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    print('bender...', flush=True)
    bender_all()
    print('  seasons:', sorted(BENDER), flush=True)
    print('shamsports...', flush=True)
    sham_all()
    print('  players:', len(SHAM), flush=True)
    for name, brid, case in PLAYERS:
        r = res.get(brid) or {'name': name, 'case': case}
        if 'espn' not in r or not r.get('espn_id'):
            aid = ESPN_ID.get(brid) or espn_id(name)
            r['espn_id'] = aid
            r['espn'] = espn(aid) if aid else {}
        if 'br' not in r or not r['br']:
            r['br'] = br(brid)
        r['bender'] = {s: v[norm(name)] for s, v in BENDER.items() if norm(name) in v}
        r['sham'] = SHAM.get(norm(name), [])
        res[brid] = r
        json.dump(res, open(OUT, 'w'), indent=1)    # checkpoint after every player
        print(f"{name}: espn {len(r['espn'])} seasons, br {len(r['br'].get('salaries', {}))}, bender {len(r['bender'])}, sham {len(r['sham'])}", flush=True)
    json.dump({'blocked': sorted(BLOCKED)}, open(OUT.replace('.json', '_meta.json'), 'w'))


if __name__ == '__main__':
    main()
