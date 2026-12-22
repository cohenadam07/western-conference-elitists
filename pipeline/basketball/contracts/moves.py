"""moves.py — runs the contracts refresh within hours of a trade, signing, extension or waiver (B450).

The Mac wakes the refresh every three hours, but outside the busy windows only the 10:40 PM wake was a run, so a morning
trade waited for the night. Now every other wake asks ESPN's transactions (one small page) whether a contract moved since
the last good run, and runs if one did.

    python3 moves.py        what has moved since the last good run"""
import datetime as dt
import json
import os
import re
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'out', 'refresh_last.json')
URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season={}&limit=200'
CONTRACT = re.compile(r'\b(signed|re-signed|waived|acquired|traded|claimed|extension|extended|converted|exercised|declined|released|bought out|buyout)\b', re.I)
STAFF = re.compile(r'\b(coach|general manager|president|vice president|scout|trainer|assistant|executive|director)\b', re.I)
DAYS = 10


def fetch(year):
    with urllib.request.urlopen(urllib.request.Request(URL.format(year), headers={'User-Agent': 'Mozilla/5.0 (compatible; transactions-check/1.0)'}), timeout=30) as r:
        return json.load(r)


def lines(page, today):
    """{'date|team|text'} of the last DAYS days that change a contract. A line can name a coach and a player; one naming only staff is not a move."""
    since, out = (today - dt.timedelta(days=DAYS)).isoformat(), set()
    for t in page.get('transactions') or []:
        text, day = (t.get('description') or '').strip(), (t.get('date') or '')[:10]
        for part in re.split(r'(?<=[a-z\d)])\.\s+(?=[A-Z])', text):
            if day >= since and CONTRACT.search(part) and not STAFF.search(part):
                out.add(f"{day}|{(t.get('team') or {}).get('abbreviation', '')}|{part.rstrip('.')}")
    return out


def now_listed(today=None, get=fetch):
    today = today or dt.date.today()
    got = set()
    for y in sorted({today.year, (today - dt.timedelta(days=DAYS)).year}):       # ESPN files them by calendar year
        got |= lines(get(y), today)
    return got


def since_last(last, today=None, get=fetch):
    """The moves the last good run had not seen, or [] when there is no list to compare with or ESPN can't be read."""
    if 'moves_seen' not in last:
        return []
    try:
        return sorted(now_listed(today, get) - set(last['moves_seen']))
    except Exception as e:  # noqa: BLE001 - the nightly run does not depend on this page
        print(f'moves: ESPN could not be read ({e})')
        return []


if __name__ == '__main__':
    print('\n'.join(since_last(json.load(open(STATE)) if os.path.exists(STATE) else {})) or 'nothing new')
