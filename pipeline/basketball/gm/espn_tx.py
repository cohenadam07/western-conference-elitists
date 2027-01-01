"""
espn_tx.py — ESPN's NBA transactions, one calendar year per request (Nov 2000 on). Reachable
from the cloud; the daily lane in Module 8 reads the same endpoint.

    python3 espn_tx.py [first] [last]     # -> out/espn_tx.json (2000 to this year)

ESPN files them by calendar year, so an NBA season is on two pages (B625): years() says which ones are still changing.

The cloud starts with no cached pages, so every run asks for every year. A year that does not answer keeps the lines the
last good run read (out/espn_tx.json travels in the state), with a warning; with none to keep, the run stops (B671: on Dec
31, 2026 one page of 27 went missing without a word, and three 2002 coach hires fell back to their first game).
"""
import datetime as dt
import json, os, sys, time
from fetch import get

OUT = os.path.join(os.path.dirname(__file__), 'out')


def url(y):
    return f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season={y}&limit=1000'


def years(today):
    """The pages that can still change on a day: this year's, and last year's through January (a late December line)."""
    y = int(today[:4])
    return [y - 1, y] if today[5:7] == '01' else [y]


def page(y, tries=3, wait=10):
    """The year's page, asked again when ESPN is down or slow, never when it says no (403, 429)."""
    for i in range(tries):
        c, b = get(url(y), delay=2)
        if c == 200 or c in (403, 429) or i == tries - 1:
            return c, b
        time.sleep(wait)


def last_good():
    """{page: its lines} from the last run that wrote the file."""
    p, by = os.path.join(OUT, 'espn_tx.json'), {}
    for x in json.load(open(p)) if os.path.exists(p) else []:
        by.setdefault(x['source'], []).append(x)
    return by


def year(y):
    c, b = page(y)
    if c != 200:
        return None
    d = json.loads(b)
    assert d.get('pageCount', 1) <= 1, f'{y}: more than one page'
    return [{'date': t['date'][:10], 'team': t['team']['abbreviation'], 'team_name': t['team']['displayName'],
             'text': t['description'], 'source': url(y)} for t in (d['transactions'] if d.get('count') != 0 else [])]      # a year with no line yet has no list at all (B672, Jan 1 2027)


if __name__ == '__main__':
    a, z = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (2000, dt.date.today().year)      # B625: the last year was typed (2026)
    rows, last = [], last_good()
    for y in range(a, z + 1):
        r = year(y)
        kept = last.get(url(y), [])
        if r is None or len(r) < 0.9 * len(kept):          # no answer, or a page cut short
            if not kept and y < z:                         # the newest year's page may not be up yet on New Year's Day
                sys.exit(f'espn_tx.py: ESPN gave no {y} transactions and none are on file')
            print(f"::warning::ESPN's {y} transactions {'did not come' if r is None else f'came with {len(r)} lines'}; the {len(kept)} read last time stand", flush=True)
            r = kept
        print(y, len(r), flush=True)
        had = {(x['date'], x['team'], x['text']) for x in rows if x['source'] == url(y - 1)}
        rows += [x for x in r or [] if (x['date'], x['team'], x['text']) not in had]      # a line on both pages counts once
    os.makedirs(OUT, exist_ok=True)
    json.dump(rows, open(os.path.join(OUT, 'espn_tx.json'), 'w'))
    print('rows', len(rows))
