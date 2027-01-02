"""teams_agree.py: is every NBA player on the same team everywhere on the site? (B626, Dec 30 2026)

Each product learns of a trade its own way: cards, projections and fantasy from ESPN's rosters, contracts from Basketball-
Reference (or follow_trades.py), GM Savant and the trade web from its ledger. When Anthony Davis was traded, the cards moved
that night while the contracts and GM Savant did not, and no light said so. This compares them after every GM Savant refresh.

    GM_OUT=<GM Savant's working files> python3 teams_agree.py      -> data/teams-agree.json (what differs, and since when)
    exit 0 all agree; 2 something differs (amber); 1 something has differed for RED_AFTER_DAYS days, or nothing could be compared

The projections' player list is the yardstick: it is the men on an ESPN roster now. A man with no contract on file, or none on
GM Savant's ledger, is counted as not compared, never as agreeing. A man whose trade is agreed but not official yet
(trade_list.py) is listed and never turns the light red: ESPN moves him early, and his old team is still right.

It also compares how many picks each team got in every official trade since last season, by year and round, with Hoops Rumors' lists
(B653): Basketball-Reference had left the picks out of trades since June 2026 and nothing said so."""
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STATE = os.path.join(ROOT, 'data', 'teams-agree.json')
RED_AFTER_DAYS = 3
FEWEST = 400                    # rostered men compared: fewer means a file is broken, not that the league shrank
BR = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
WHERE = {'cards': 'player card', 'contracts': 'contract', 'gm': 'GM Savant'}


def on_contracts(contracts, season):
    """{nba_id: teams his live contracts are counted on this season}; dead money is another team's bill, not his team."""
    out = {}
    for c in contracts:
        for s in c['seasons']:
            if c.get('nba_id') and s['season'] == season and not s['dead_money'] and not c.get('ended'):
                out.setdefault(int(c['nba_id']), set()).add(s['team'])
    return out


def on_ledger(events, br_to_nba):
    """{nba_id: the team GM Savant's ledger has him on}: where his last dated move sent him, if to a team."""
    last = {}
    for e in events:
        if e['asset'].startswith('player:') and e.get('date'):
            b = e['asset'][7:]
            if b in br_to_nba and (b not in last or e['date'] >= last[b]['date']):
                last[b] = e
    return {br_to_nba[b]: {BR.get(e['to'], e['to'])} for b, e in last.items() if len(e.get('to') or '') == 3}


def compare(now, places):
    """now: {nba_id: (name, team)}; places: {where: {nba_id: teams}} -> (differences, {where: how many were compared})."""
    out, n = [], {}
    for where, have in places.items():
        both = [i for i in now if have.get(i)]
        n[where] = len(both)
        out += [{'nba_id': i, 'player': now[i][0], 'team': now[i][1], 'where': where, 'says': '/'.join(sorted(have[i]))} for i in both if now[i][1] not in have[i]]
    return sorted(out, key=lambda x: (x['where'], x['player'])), n


def dated(diffs, before, today):
    """Each difference with the day it was first seen: a man who moves again starts a new count, and so does a trade the day it is official."""
    k = lambda d: (d['nba_id'], d['where'], d['team'], d.get('trade') == 'agreed')  # noqa: E731
    old = {k(d): d['since'] for d in before}
    return [{**d, 'since': old.get(k(d), today)} for d in diffs]


def dated_gaps(gaps, before, today):
    """Each pick difference with the day it was first seen."""
    k = lambda g: (g['date'], g['team'], str(g['missing']), str(g['extra']), g['no_trade'])  # noqa: E731
    old = {k(g): g['since'] for g in before}
    return [{**g, 'since': old.get(k(g), today)} for g in gaps]


def gap_line(gaps):
    """The pick differences in words, the first three with their story."""
    name = lambda ps: ', '.join(f"{y} {'pick' if r == 0 else 'first' if r == 1 else 'second'}" for y, r in ps)  # noqa: E731
    say = lambda g: ' and '.join(x for x in (g['no_trade'] and 'no trade on file', g['missing'] and 'lacks ' + name(g['missing']), g['extra'] and 'has ' + name(g['extra']) + ' too many') if x)  # noqa: E731
    return f"GM Savant's picks differ from Hoops Rumors' trade list ({len(gaps)}): " + '; '.join(f"{g['date']} {g['team']} {say(g)} {g['story']}" for g in gaps[:3]) + ('; and more' if len(gaps) > 3 else '')


def verdict(diffs, compared, today, gaps=()):
    """-> (exit code, the Control Room's line). gaps: pick differences (trade_list.pick_gaps), amber, red from the third day like the rest."""
    rc, line = teams_verdict(diffs, compared, today)
    if not gaps:
        return rc, line
    late = any((dt.date.fromisoformat(today) - dt.date.fromisoformat(g['since'])).days >= RED_AFTER_DAYS for g in gaps)
    return 1 if rc == 1 or late else 2, gap_line(gaps) + '. ' + line      # first: the Control Room keeps the line's first 900 characters


def teams_verdict(diffs, compared, today):
    thin = [w for w, n in compared.items() if n < FEWEST]
    if thin:
        return 1, 'teams not compared: ' + ', '.join(f'{WHERE[w]} has only {compared[w]} of the rostered players' for w in thin)
    if not diffs:
        return 0, 'every player is on the same team on ' + ', '.join(f'{WHERE[w]}s ({n})' if w != 'gm' else f'GM Savant ({n})' for w, n in compared.items())
    age = lambda d: (dt.date.fromisoformat(today) - dt.date.fromisoformat(d['since'])).days  # noqa: E731
    # a trade that is agreed but not official: ESPN has moved him already and the old team is still right (B647)
    old = [d for d in diffs if age(d) >= RED_AFTER_DAYS and d.get('trade') != 'agreed']
    show = sorted(diffs, key=lambda d: (d.get('trade') == 'agreed', d['since']))[:6]
    say = lambda d: 'agreed, not official' if d.get('trade') == 'agreed' else f'{age(d)}d'  # noqa: E731
    line = f"{len(diffs)} differ: " + '; '.join(f"{d['player']} is on {d['team']}, {WHERE[d['where']]} says {d['says']} ({say(d)})" for d in show) + ('; and more' if len(diffs) > 6 else '')
    late = sorted({d['story'] for d in diffs if d.get('trade') == 'official' and d['where'] == 'gm'})
    if late:
        line += '. Official and not in GM Savant: ' + ' '.join(late)
    return (1 if old else 2), line


def main():
    today = dt.date.today().isoformat()
    try:
        load = lambda *p: json.load(open(os.path.join(ROOT, *p)))  # noqa: E731
        proj = load('public', 'savant-proj.json')
        now = {int(i): (p['name'], p['team']) for i, p in proj['players'].items() if p.get('team')}
        cur = load('pipeline', 'basketball', 'contracts', 'data', 'contracts_current.json')
        sys.path.insert(0, os.path.join(HERE, 'contracts'))
        import gm_path
        events = json.load(open(gm_path.out('ledger_events.json')))
        br = {c['br_id']: int(c['nba_id']) for c in cur['contracts'] if c.get('br_id') and c.get('nba_id')}
        cards = load('public', 'savant-current.json')['data'][proj['season']]['players']
        places = {'cards': {int(p['id']): {p['team']} for p in cards if p.get('team')},
                  'contracts': on_contracts(cur['contracts'], proj['season']), 'gm': on_ledger(events, br)}
        diffs, n = compare(now, places)
        state = json.load(open(STATE)) if os.path.exists(STATE) else {}
        before, gaps_before = state.get('differ', []), state.get('picks', [])
        unread, gaps = '', gaps_before
        import trade_list
        try:
            lists = trade_list.lists()
            diffs = trade_list.explain(diffs, lists[0], {i: b for b, i in br.items()})
            gaps = dated_gaps(trade_list.pick_gaps([t for x in lists for t in x], events), gaps_before, today)
        except Exception as e:  # noqa: BLE001 - without the list every difference counts toward red, as before, and yesterday's pick differences stand
            unread = f'. The trade list was not read ({e}): nothing here is known to be only agreed, and picks were not compared'
        diffs = dated(diffs, before, today)
        rc, line = verdict(diffs, n, today, gaps)
        if unread:
            rc, line = rc or 2, line + unread
        if diffs != before or gaps != gaps_before or not state:         # no commit for a night with no news
            json.dump({'about': 'NBA players whose team is not the same everywhere on the site (pipeline/basketball/teams_agree.py)', 'red_after_days': RED_AFTER_DAYS,
                       'differ': diffs, 'picks': gaps}, open(STATE, 'w'), indent=1, ensure_ascii=False)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - a check that cannot run is red, not silent
        rc, line = 1, f'teams not compared: {e}'
    print(line)
    if os.environ.get('TEAMS_DETAIL'):
        open(os.environ['TEAMS_DETAIL'], 'w').write(line)
    return rc


if __name__ == '__main__':
    sys.exit(main())
