"""fetch_history.py — Module 3 source pull: salary history (polite, cached, checkpointed, resumable).

    python3 fetch_history.py br       # BR team-season salary tables, 2016-17..2025-26 only (~300 pages, 10 s each),
                                      # not before BR_NOT_BEFORE; stops for good on a 403/429
    python3 fetch_history.py espn     # ESPN contract seasons for every player active 1999-00..2025-26 (~20,000
                                      # requests, ~22 h at 4 s; one name search per player, then his records)

The two run on different sites, so they may run at the same time (never two requests to one site at once).
Each writes facts only to out/history_<step>.json and checkpoints every few items; rerun to resume.
"""
import gzip
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from diskguard import guard  # noqa: E402
from releases import get  # noqa: E402

GM = '/Users/adamcohen/western-conference-elitists/.claude/worktrees/gm-savant/pipeline/basketball/gm/out/facts'


def out_path(step):
    return os.path.join(HERE, 'out', f'history_{step}.json')


def load(step):
    p = out_path(step)
    return json.load(open(p)) if os.path.exists(p) else {}


def save(step, d):
    p = out_path(step)
    json.dump(d, open(p + '.tmp', 'w'))
    os.replace(p + '.tmp', p)


def team_seasons():
    """(season, BR team code) for every team-season, from GM Savant's BR season totals (no new requests)."""
    out = []
    for y in range(1985, 2027):
        codes = sorted({r[1] for r in json.load(gzip.open(f'{GM}/totals_{y}.json.gz')) if r[1] not in ('TOT', '2TM', '3TM', '4TM')})
        out += [(y, c) for c in codes]
    return out


def players_since_1999():
    seen = {}
    for y in range(2000, 2027):
        for brid, tm, mins, name in json.load(gzip.open(f'{GM}/totals_{y}.json.gz')):
            seen.setdefault(brid, name)
    return seen


PLAYED = {}


def load_played():
    for y in range(1980, 2027):
        for brid, *_ in json.load(gzip.open(f'{GM}/totals_{y}.json.gz')):
            PLAYED.setdefault(brid, set()).add(y)


# Adam, Nov 23 2026, after BR's 429 at 2026-11-23 19:32 ET: wait at least 24 hours; then only 2016-17 to 2025-26 (BR is
# the independent second source only from 2016-17; 1990-91 to 2015-16 copy Bender and are skipped for good), one page
# every 10 seconds, only this session fetching from BR; on another 429, stop for good (BR_STOPPED is written and the
# step refuses to run again) and ESPN alone covers the era.
BR_NOT_BEFORE = '2026-11-24 19:32'
BR_SEASONS = range(2017, 2027)
BR_DELAY = 10
BR_STOPPED = os.path.join(HERE, 'out', 'BR_STOPPED')


def br_step():
    import datetime
    import time
    if os.path.exists(BR_STOPPED):
        print('BR pull stopped for good:', open(BR_STOPPED).read().strip(), flush=True)
        return
    start = datetime.datetime.strptime(BR_NOT_BEFORE, '%Y-%m-%d %H:%M')
    while datetime.datetime.now() < start:          # local time on this Mac (ET)
        time.sleep(min(600, max(1, (start - datetime.datetime.now()).total_seconds())))
    guard('fetch_history br')
    d = load('br')
    import html as H
    todo = [(y, c) for y, c in team_seasons() if y in BR_SEASONS and f'{c}-{y}' not in d]
    print(datetime.datetime.now().isoformat(timespec='seconds'), len(todo), 'team-seasons to read', flush=True)
    for k, (y, c) in enumerate(todo):
        url = f'https://www.basketball-reference.com/teams/{c}/{y}.html'
        code, b = get(url, delay=BR_DELAY)
        rows = []
        if code == 200:
            t = b.decode('utf8', 'replace').replace('<!--', '').replace('-->', '')
            i = t.find('id="salaries2"')
            if i >= 0:
                seg = t[i:t.find('</table>', i)]
                for row in re.findall(r'<tr[^>]*>(.*?)</tr>', seg, re.S):
                    nm = re.search(r'data-stat="player"[^>]*>(.*?)</t[hd]>', row, re.S)
                    sal = re.search(r'data-stat="salary"[^>]*>(.*?)</t[hd]>', row, re.S)
                    link = re.search(r'/players/./([a-z0-9]+)\.html', nm.group(1)) if nm else None
                    m = re.search(r'\$([\d,]+)', sal.group(1)) if sal else None
                    if nm and m:
                        rows.append([link.group(1) if link else None, H.unescape(re.sub('<[^>]+>', '', nm.group(1))).strip(), int(m.group(1).replace(',', ''))])
        elif code in (403, 429):
            import datetime
            msg = f'BR answered {code} at {datetime.datetime.now().isoformat(timespec="seconds")} on {url}'
            print(msg, '- stopping for good (Adam: no retry; ESPN alone covers the era)', flush=True)
            open(BR_STOPPED, 'w').write(msg + '\n')
            save('br', d)
            return
        d[f'{c}-{y}'] = {'url': url, 'status': code, 'rows': rows}
        if k % 10 == 0:
            save('br', d)
            print(k, c, y, len(rows), flush=True)
    save('br', d)


class Refused(Exception):
    pass


def eget(url):
    """One ESPN request: parsed fields are kept by the caller, the raw response is not stored. A refusal or a
    rate limit stops the whole pull (Adam: stop and tell me; never retry around it)."""
    c, b = get(url, delay=4, store=False)
    if c in (403, 429) or (c >= 500 and c != 503):
        raise Refused(f'ESPN answered {c} for {url}')
    return c, b


def espn_step():
    d = load('espn')
    d.setdefault('ids', {})
    d.setdefault('seasons', {})
    players = players_since_1999()
    load_played()
    todo = [b for b in players if b not in d['ids']]
    print(len(todo), 'players to resolve', flush=True)
    try:
        _espn_loop(d, players, todo)
    except Refused as e:
        save('espn', d)
        print('STOPPED:', e, '- nothing retried; rerun later to resume from the checkpoint', flush=True)
        sys.exit(2)
    save('espn', d)


def _espn_loop(d, players, todo):
    for k, brid in enumerate(todo):
        if k % 25 == 0:
            guard('fetch_history espn')
        name = players[brid]
        code, b = eget('https://site.web.api.espn.com/apis/search/v2?query=' + urllib.parse.quote(name) + '&limit=5')
        cands = []
        if code == -1:                              # network error: leave him unrecorded, the next run picks him up
            continue
        if code == 200:
            for r in json.loads(b).get('results', []):
                if r.get('type') == 'player':
                    cands += [x['uid'].split('~a:')[1] for x in r.get('contents', []) if '~l:46~' in (x.get('uid') or '')]
        played = PLAYED.get(brid, set())
        best, best_sc, lists = None, -1, {}
        for aid in cands[:3]:                       # namesakes: one list request each, keep the one whose seasons match
            c2, b2 = eget(f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{aid}/contracts?limit=60')
            refs = [it['$ref'].replace('http://', 'https://') for it in json.loads(b2).get('items', [])] if c2 == 200 else []
            yrs = {int(re.search(r'/contracts/(\d{4})', r).group(1)) for r in refs}
            sc = len(yrs & played)
            lists[aid] = refs
            if sc > best_sc:
                best, best_sc = aid, sc
        d['ids'][brid] = {'name': name, 'candidates': cands, 'chosen': best, 'overlap': best_sc}
        if best and best not in d['seasons']:
            recs = {}
            for ref in lists[best]:
                yr = int(re.search(r'/contracts/(\d{4})', ref).group(1))
                if yr > 2026:
                    continue
                c3, b3 = eget(ref)
                if c3 == 200:
                    x = json.loads(b3)
                    tm = re.search(r'/teams/(\d+)', (x.get('team') or {}).get('$ref', ''))
                    recs[f'{yr - 1}-{str(yr)[2:]}'] = [x.get('salary'), tm.group(1) if tm else None,
                                                       x.get('incomingTradeValue'), x.get('minimumSalaryException')]
            d['seasons'][best] = recs
        if k % 10 == 0:
            save('espn', d)
            print(k, name, cands[:3], flush=True)
    save('espn', d)


if __name__ == '__main__':
    if sys.argv[1] != 'br':                         # br guards once its wait is over
        guard(f'fetch_history {sys.argv[1]}')
    {'br': br_step, 'espn': espn_step}[sys.argv[1]]()
