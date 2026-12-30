"""fetch_current.py — Module 2 source pull for 2026-27 contracts (polite, cached, resumable).

    python3 fetch_current.py teams     # BR /contracts/<TEAM>.html (30) + ESPN team rosters (30): ~4 min
    python3 fetch_current.py future    # ESPN per-player contract seasons 2027-28 on, multi-year deals only
    python3 fetch_current.py hr        # Hoops Rumors 2026-27 trackers
    python3 fetch_current.py refresh   # the nightly refresh (refresh.py): every team page again if older than
                                       # CT_MAX_AGE_H hours (BR at 10 s a page; a 403/429 writes the hold file and stops),
                                       # ESPN rosters, and future seasons only for players whose ESPN contract changed

Writes facts (numbers, flags, names, ids, links) to out/current_raw.json; never page text beyond short
notes kept in ignored out/. Every page lives in ~/Basketball-Savant/cache_contracts (never fetched twice).
"""
import html as H
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from diskguard import guard  # noqa: E402
from releases import get  # noqa: E402
import reported_terms  # noqa: E402
import rookie_options  # noqa: E402

OUT = os.path.join(HERE, 'out', 'current_raw.json')
BR = ['ATL', 'BOS', 'BRK', 'CHO', 'CHI', 'CLE', 'DAL', 'DEN', 'DET', 'GSW', 'HOU', 'IND', 'LAC', 'LAL', 'MEM',
      'MIA', 'MIL', 'MIN', 'NOP', 'NYK', 'OKC', 'ORL', 'PHI', 'PHO', 'POR', 'SAC', 'SAS', 'TOR', 'UTA', 'WAS']
HR = {
    'extensions': 'https://www.hoopsrumors.com/2026/07/2026-27-nba-contract-extension-tracker.html',
    'two_way': 'https://www.hoopsrumors.com/2026/07/2026-27-nba-two-way-contract-tracker.html',
    'draft_picks': 'https://www.hoopsrumors.com/2026/07/2026-nba-draft-pick-signings.html',
    'non_guaranteed': 'https://www.hoopsrumors.com/2026/07/2026-27-non-guaranteed-contracts-by-team.html',
    'extensions_2025': 'https://www.hoopsrumors.com/2025/07/2025-26-nba-contract-extension-tracker.html',
}


def load():
    return json.load(open(OUT)) if os.path.exists(OUT) else {}


def save(d):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(d, open(OUT + '.tmp', 'w'), indent=1)
    os.replace(OUT + '.tmp', OUT)


def txt(x):
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()


BR_HOLD = os.path.expanduser(os.environ.get('CT_BR_HOLD', '~/.config/wce/contracts-br-hold'))
# GM Savant's Mac pull reads Basketball-Reference too: a block either job meets holds both (its file is read here; it
# should read this one: GM Savant's fetch.py, GM_BR_HOLD)
OTHER_HOLDS = [os.path.expanduser(os.environ.get('GM_BR_HOLD', '~/.config/wce/gm-br-hold'))]


class Blocked(Exception):
    pass


def br_team(code, delay=4, max_age_h=None):
    url = f'https://www.basketball-reference.com/contracts/{code}.html'
    c, b = get(url, delay=delay, max_age_h=max_age_h, fresh_only=max_age_h is not None)
    if c in (403, 429):
        raise Blocked(f'Basketball-Reference answered {c} on {url}')
    if c != 200:
        return {'url': url, 'status': c}
    t = b.decode('utf8', 'replace').replace('<!--', '').replace('-->', '')
    i = t.find('id="contracts"')
    seg = t[i:t.find('</table>', i)]
    head = {}
    players = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', seg, re.S):
        cells = re.findall(r'<t[hd]([^>]*)>(.*?)</t[hd]>', row, re.S)
        stats = {}
        for attr, x in cells:
            ds = re.search(r'data-stat="([^"]+)"', attr)
            if ds:
                cls = re.search(r'class="([^"]*)"', attr)
                stats[ds.group(1)] = (txt(x), cls.group(1).strip() if cls else '', x)
        if 'y1' in stats and stats.get('player', ('',))[0] == 'Player':
            head = {k: v[0] for k, v in stats.items() if re.match(r'y\d', k)}
            continue
        if 'player' not in stats or not stats['player'][0] or stats['player'][0] in ('Player', 'Team Totals'):
            continue
        link = re.search(r'/players/./([a-z0-9]+)\.html', stats['player'][2])
        seasons = {}
        for k, (v, cls, _) in stats.items():
            m = re.search(r'\$([\d,]+)', v)
            if re.match(r'y\d', k) and m and k in head:
                seasons[head[k]] = {'amount': int(m.group(1).replace(',', '')), 'class': cls}
        players.append({'name': stats['player'][0], 'br_id': link.group(1) if link else None, 'seasons': seasons,
                        'guaranteed': stats.get('remain_gtd', ('',))[0]})
    j = t.find('id="payroll-notes"')
    notes = {}
    if j >= 0:
        nseg = t[j:t.find('</table>', j)]
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', nseg, re.S):
            pl = re.search(r'data-stat="player"[^>]*>(.*?)</t[hd]>', row, re.S)
            nt = re.search(r'data-stat="notes"[^>]*>(.*?)</t[hd]>', row, re.S)
            link = re.search(r'/players/./([a-z0-9]+)\.html', pl.group(1)) if pl else None
            if pl and nt:
                notes.setdefault(link.group(1) if link else txt(pl.group(1)),
                                 {'name': txt(pl.group(1)), 'notes': [s.strip() for s in re.split(r'(?<=\.)\s+', txt(nt.group(1))) if s.strip()]})
    return {'url': url, 'players': players, 'notes': notes, 'columns': head}


def br_league(max_age_h=None):
    """Basketball-Reference's league-wide contract list: {br_id: {team, seasons}}, the fallback for a player its own team
    page leaves out (complete.py). Every team's row is kept, and only a row for the same team is used."""
    url = 'https://www.basketball-reference.com/contracts/players.html'
    c, b = get(url, delay=10, max_age_h=max_age_h, fresh_only=max_age_h is not None)
    if c in (403, 429):
        raise Blocked(f'Basketball-Reference answered {c} on {url}')
    if c != 200:
        return {'url': url, 'status': c, 'players': {}}
    t = b.decode('utf8', 'replace').replace('<!--', '').replace('-->', '')
    head, out = {}, {}
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S):
        st = {}
        for attr, x in re.findall(r'<t[hd]([^>]*)>(.*?)</t[hd]>', row, re.S):
            ds = re.search(r'data-stat="([^"]+)"', attr)
            if ds:
                st[ds.group(1)] = x
        if txt(st.get('player', '')) == 'Player':
            head = {k: txt(v) for k, v in st.items() if re.match(r'y\d', k)}
            continue
        link, tm = re.search(r'/players/./([a-z0-9]+)\.html', st.get('player', '')), re.search(r'/contracts/([A-Z]{3})\.html', row)
        if link and tm:
            seasons = {}
            for k, v in st.items():
                m = re.search(r'\$([\d,]+)', txt(v)) if k in head else None
                if m:
                    seasons[head[k]] = int(m.group(1).replace(',', ''))
            out.setdefault(link.group(1), []).append({'team': {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}.get(tm.group(1), tm.group(1)), 'seasons': seasons})
    return {'url': url, 'players': out}


def ten_day_teams(today):
    """Teams with a 10-day signed in the last 30 days (NBA.com's movement, read by GM Savant's Mac lane)."""
    import datetime as dt
    import gzip
    import gm_path
    from complete import SLUG
    since = (today - dt.timedelta(days=30)).isoformat()
    rows = json.load(gzip.open(gm_path.out('facts', 'nba_movement.json.gz')))
    return {SLUG[r['TEAM_SLUG']] for r in rows if r['TRANSACTION_DATE'][:10] >= since and '10-Day' in r['TRANSACTION_DESCRIPTION'] and r.get('TEAM_SLUG') in SLUG}


def espn_schedule(tid, max_age_h=None):
    """A team's regular-season game days (Eastern): a 10-day runs to its third game if that is later than ten days."""
    import datetime as dt
    from zoneinfo import ZoneInfo
    c, b = get(f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/schedule', delay=4, max_age_h=max_age_h)
    if c != 200:
        return []
    return sorted({dt.datetime.fromisoformat(e['date'].replace('Z', '+00:00')).astimezone(ZoneInfo('America/New_York')).date().isoformat()
                   for e in json.loads(b).get('events', []) if (e.get('seasonType') or {}).get('type', 2) == 2})


def espn_teams():
    c, b = get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams', delay=4)
    teams = json.loads(b)['sports'][0]['leagues'][0]['teams']
    return {t['team']['id']: t['team']['abbreviation'] for t in teams}


def espn_roster(tid, max_age_h=None):
    url = f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/roster'
    c, b = get(url, delay=4, max_age_h=max_age_h)
    if c != 200:
        return {'url': url, 'status': c}
    out = []
    for a in json.loads(b).get('athletes', []):
        k = a.get('contract') or {}
        out.append({'espn_id': a['id'], 'name': a.get('displayName'), 'experience': (a.get('experience') or {}).get('years'),
                    'status': (a.get('status') or {}).get('name'),
                    'contract': {x: k.get(x) for x in ('salary', 'incomingTradeValue', 'outgoingTradeValue', 'yearsRemaining',
                                                        'salaryRemaining', 'minimumSalaryException', 'tradeRestriction', 'optionType', 'birdStatus')}
                    | {'kicker': (k.get('tradeKicker') or {}).get('percentage') if (k.get('tradeKicker') or {}).get('active') else 0,
                       'poison_pill': (k.get('poisonPillProvision') or {}).get('active'),
                       'base_year': (k.get('baseYearCompensation') or {}).get('active'),
                       'season': (k.get('season') or {}).get('year')}})
    return {'url': url, 'athletes': out}


# ESPN's sports.core.api.espn.com answers its own robots.txt with 403. Under RFC 9309 (s.2.3.1.3) a robots.txt that is
# unavailable, any 4xx, means no restrictions; the host serves these pages without one. Adam decided Nov 29, 2026 to keep
# reading it, at 4 s a request and only for players whose contract changed. A 403 or 429 on a page itself still means stop.
def espn_future(aid, max_age_h=None):
    base = f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/athletes/{aid}/contracts'
    c, b = get(base + '?limit=50', delay=4, max_age_h=max_age_h)
    if c != 200:
        return {'status': c}
    out = {}
    for it in json.loads(b).get('items', []):
        ref = it['$ref'].replace('http://', 'https://')
        yr = int(re.search(r'/contracts/(\d{4})', ref).group(1))
        if yr < 2028:
            continue
        c2, b2 = get(ref, delay=4, max_age_h=max_age_h)
        if c2 == 200:
            d = json.loads(b2)
            team = re.search(r'/teams/(\d+)', (d.get('team') or {}).get('$ref', ''))
            out[f'{yr - 1}-{str(yr)[2:]}'] = {'salary': d.get('salary'), 'team_espn': team.group(1) if team else None,
                                              'url': ref.split('?')[0]}
    return out


def main(step):
    guard(f'fetch_current {step}')
    d = load()
    if step == 'teams':
        d.setdefault('br', {})
        for code in BR:
            if code not in d['br'] or 'players' not in d['br'][code]:
                d['br'][code] = br_team(code)
                save(d)
                print('BR', code, len(d['br'][code].get('players', [])), 'rows', len(d['br'][code].get('notes', {})), 'notes', flush=True)
        d['espn_teams'] = d.get('espn_teams') or espn_teams()
        d.setdefault('espn', {})
        for tid, ab in d['espn_teams'].items():
            if tid not in d['espn']:
                d['espn'][tid] = espn_roster(tid) | {'abbr': ab}
                save(d)
                print('ESPN', ab, len(d['espn'][tid].get('athletes', [])), flush=True)
    elif step == 'future':
        d.setdefault('espn_future', {})
        todo = [a for r in d['espn'].values() for a in r.get('athletes', [])
                if (a['contract'].get('yearsRemaining') or 0) > 1 and a['espn_id'] not in d['espn_future']]
        print(len(todo), 'players with multi-year deals to read', flush=True)
        for k, a in enumerate(todo):
            d['espn_future'][a['espn_id']] = espn_future(a['espn_id'])
            if k % 10 == 0:
                save(d)
                print(k, a['name'], flush=True)
        save(d)
    elif step == 'refresh':
        age = float(os.environ.get('CT_MAX_AGE_H', '12'))
        d.setdefault('br', {})
        d.setdefault('espn', {})
        d['espn_teams'] = d.get('espn_teams') or espn_teams()
        d['hr'] = d.get('hr') or {}
        for k, u in {**HR, **{f'free_agents_{s}': u for s, u in reported_terms.LISTS.items()}}.items():   # B454: read once a day; they had been read only when the checkout was made
            c, b = get(u, delay=6, max_age_h=20)
            d['hr'][k] = {'url': u, 'status': c}
        for season, u in rookie_options.TRACKERS.items():     # B410: read again each night until every option is decided
            c, b = get(u, delay=6)
            if c == 200 and not rookie_options.settled(b.decode('utf8', 'replace'), season):
                c, b = get(u, delay=6, max_age_h=age)
            d['hr']['rookie_options'] = {'url': u, 'status': c}
        held = next((h for h in [BR_HOLD] + OTHER_HOLDS if os.path.exists(h)), None)
        if held:
            print('Basketball-Reference held (cached pages only):', held, '-', open(held).read().strip()[:200], flush=True)
        else:
            try:
                for code in BR:
                    d['br'][code] = br_team(code, delay=10, max_age_h=age)
                    save(d)
                    print('BR', code, len(d['br'][code].get('players', [])), flush=True)
                d['br_league'] = br_league(max_age_h=age)
                save(d)
            except Blocked as e:
                os.makedirs(os.path.dirname(BR_HOLD), exist_ok=True)
                open(BR_HOLD, 'w').write(f'{e} (refresh stopped; delete this file to allow Basketball-Reference again)\n')
                save(d)
                print('STOPPED:', e, flush=True)
                sys.exit(3)
        old = {a['espn_id']: a['contract'] for r in (d.get('espn') or {}).values() for a in r.get('athletes', [])}
        for tid, ab in d['espn_teams'].items():
            d['espn'][tid] = espn_roster(tid, max_age_h=age) | {'abbr': ab}
            save(d)
        changed = [a for r in d['espn'].values() for a in r.get('athletes', [])
                   if a['contract'] != old.get(a['espn_id']) and (a['contract'].get('yearsRemaining') or 0) > 1]
        for a in changed:
            d.setdefault('espn_future', {})[a['espn_id']] = espn_future(a['espn_id'], max_age_h=age)
        import datetime as dt
        want = ten_day_teams(dt.date.today())
        codes = {'GS': 'GSW', 'NO': 'NOP', 'NY': 'NYK', 'SA': 'SAS', 'UTAH': 'UTA', 'WSH': 'WAS'}
        d['schedule'] = {codes.get(ab, ab): espn_schedule(tid, max_age_h=age) for tid, ab in d['espn_teams'].items() if codes.get(ab, ab) in want}
        save(d)
        print('ESPN rosters refreshed;', len(changed), 'changed multi-year contracts re-read', flush=True)
    elif step == 'hr':
        d.setdefault('hr', {})
        for k, u in HR.items():
            c, b = get(u, delay=6)
            d['hr'][k] = {'url': u, 'status': c}
            print('HR', k, c, flush=True)
        save(d)


if __name__ == '__main__':
    main(sys.argv[1])
