#!/usr/bin/env python3
"""
Official UFC rankings for UFC Savant, read from Wikipedia's "UFC rankings" page.

Why Wikipedia: UFC.com blocks non-browser fetches, and the two free JSON mirrors we tried
(octagon-api.com, ESPN's rankings feed) were months to years stale on Sep 9, 2026.
Wikipedia's page is maintained within days of each card and states its own release date
("Rankings released on September 5, 2026, after UFC Fight Night: ..."), which we keep.

Writes raw/rankings.json:
  {"fetched": "...", "released": "2026-09-05",
   "lists": {"LW": {"champion": "Justin Gaethje", "interim": null, "ranked": [[1, "Ilia Topuria"], ...]},
             "P4P_M": {"champion": null, "ranked": [...]}, ...}}

Names, not ids — build.py matches them to ufcstats fighters. Each name carries the list's own
rank number, because two fighters can share one ("12 (T)", then 14). If the fetch or parse fails,
the previous file is kept. A division whose table is missing, or has a row we can't read, keeps its
previous list: a champion we can't read is not a vacant title.
"""
import json, os, re
from datetime import datetime

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'raw', 'rankings.json')
URL = 'https://en.wikipedia.org/w/api.php?action=parse&page=UFC_rankings&prop=wikitext&format=json&formatversion=2'

SECTIONS = {
    "men's pound-for-pound": 'P4P_M', "women's pound-for-pound": 'P4P_F',
    'flyweight': 'FLW', 'bantamweight': 'BW', 'featherweight': 'FW', 'lightweight': 'LW',
    'welterweight': 'WW', 'middleweight': 'MW', 'light heavyweight': 'LHW', 'heavyweight': 'HW',
    "women's strawweight": 'WSW', "women's flyweight": 'WFLW', "women's bantamweight": 'WBW',
    "women's featherweight": 'WFW',
}


def clean_name(s):
    s = re.sub(r'\[\[([^\]|]*)\|([^\]]*)\]\]', r'\2', s)     # [[Article|Shown]] -> Shown
    s = re.sub(r'\[\[([^\]]*)\]\]', r'\1', s)                 # [[Name]] -> Name
    s = re.sub(r'\{\{[^}]*\}\}', '', s)                       # templates
    s = re.sub(r'<[^>]+>', '', s)
    return s.replace("'''", '').strip()


RANK = re.compile(r'(?:\{\{Tooltip\|(IC|C)\|[^}]*\}\}|(IC|C)|(\d+)(?:\s*\(T\))?)')


def rank_of(cell):
    """A rank cell's text -> 'C', 'IC' or the number; None when it can't be read. Written several ways on the page:
    {{Tooltip|C|Champion}}, a plain C, 7, or 12 (T) for a tie."""
    cell = re.sub(r"^(?:\s*[\w-]+\s*=\s*(?:\"[^\"]*\"|[^\s|\"]+))+\s*\|(?!\|)", '', cell)     # style="..." |
    m = RANK.fullmatch(cell.replace("'''", '').strip())
    if not m:
        return None
    return m.group(1) or m.group(2) or int(m.group(3))


def parse(wikitext):
    """(release date, {division: its list}, {division: why its table can't be trusted})."""
    lists, unread = {}, {}
    released = None
    m = re.search(r'Rankings released on ([A-Z][a-z]+ \d{1,2}, \d{4})', wikitext)
    if m:
        try:
            released = datetime.strptime(m.group(1), '%B %d, %Y').strftime('%Y-%m-%d')
        except ValueError:
            pass
    parts = re.split(r'^===?\s*(.+?)\s*===?\s*$', wikitext, flags=re.M)
    # parts: [pre, title, body, title, body, ...]
    for i in range(1, len(parts) - 1, 2):
        title = clean_name(parts[i]).lower().replace('–', '-')
        key = None
        for name, k in SECTIONS.items():
            if title == name or title.startswith(name + ' ') or title == name + ' rankings':
                key = k
        if not key:
            continue
        body = parts[i + 1]
        tbl = body.find('{|')
        if tbl < 0:
            continue
        body = body[tbl:body.find('|}', tbl)]
        champion, interim, ranked = None, None, []
        unread.pop(key, None)                    # the page can carry two sets of lists: the last one is the one kept
        for row in body.split('|-'):
            heads = [ln.strip()[1:] for ln in row.splitlines() if ln.strip().startswith('!')]
            if len(heads) != 1:                  # a column header row has many; the tail of a split row has none
                continue
            tag = rank_of(heads[0])
            if tag is None:
                unread[key] = f'rank cell not read: {heads[0].strip()!r}'
                continue
            # the name is the first cell after the flag cell; linked or plain text
            name = None
            for line in row.splitlines():
                line = line.strip()
                if line.startswith('|') and 'flagicon' not in line and not line.startswith('|}'):
                    name = clean_name(line.lstrip('|').strip())
                    break
            if not name:
                unread[key] = f'no name beside rank {tag}'
                continue
            if tag == 'C':
                champion = None if 'vacant' in name.lower() else name
            elif tag == 'IC':
                interim = name
            else:
                ranked.append([tag, name])
        ranked.sort(key=lambda x: x[0])              # stable: tied fighters stay in the page's order
        lists[key] = {'champion': champion, 'interim': interim, 'ranked': ranked}
    return released, lists, unread


def hold(lists, unread, was):
    """A division whose table had a row we couldn't read, or that is on file and not on the page this time, keeps
    the list on file. Only a table we read in full can say a title is vacant."""
    unread = {**{k: 'its table is not on the page' for k in (was.get('lists') or {}) if k not in lists}, **unread}
    for key, why in unread.items():
        old = (was.get('lists') or {}).get(key)
        if old:
            lists[key] = old
        else:
            lists.pop(key, None)
        print(f'rankings: {key} {"keeps its previous list" if old else "left out"}: {why}')
    return lists


def main():
    try:
        import time
        for attempt in range(4):
            r = requests.get(URL, timeout=30, headers={'User-Agent': 'wcehoops-ufc-savant/1.0 (https://wcehoops.com)'})
            if r.status_code == 429 and attempt < 3:
                time.sleep(20 * (attempt + 1)); continue
            break
        r.raise_for_status()
        released, lists, unread = parse(r.json()['parse']['wikitext'])
        was = json.load(open(PATH)) if os.path.exists(PATH) else {}
        hold(lists, unread, was)
    except Exception as e:  # noqa
        print('rankings: fetch/parse failed, keeping previous file:', e)
        return
    ok = [k for k, v in lists.items() if len(v['ranked']) >= 10]
    if len(ok) < 10:
        print('rankings: parse looked incomplete, keeping previous file:', {k: len(v['ranked']) for k, v in lists.items()})
        return
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    json.dump({'fetched': datetime.utcnow().strftime('%Y-%m-%d'), 'released': released, 'lists': lists},
              open(PATH, 'w'), indent=0, ensure_ascii=False)
    print('rankings released', released, '·', ', '.join(f'{k} {("C:" + v["champion"]) if v["champion"] else "vacant"} +{len(v["ranked"])}' for k, v in lists.items()))


if __name__ == '__main__':
    main()
