"""season_end.py — who holds each contract at the start of a team's last regular-season game (Module 3).

The tax (and, from 2023-24, the apron a team is judged by) is measured on Team Salary "as of the start of its last
Regular Season game" (rules tax_last_game_1999/2005/2011/2017, tax_team_salary for 2023). A salary list is a
snapshot from some other day, so a player traded in January (Luol Deng, CHI to CLE, 2014-01-06) sits on the wrong
team's books. This replays GM Savant's transaction ledger (read-only; no new requests) to place each salary row:

- a TRADE moves the contract: the row follows the player from the team that traded him to the team that got him;
- a WAIVE or RELEASE leaves it behind as dead money, unless the next move is a waiver CLAIM, which takes the
  contract with it;
- a new SIGNING is a new contract, so the old row stops there;
- moves after the team's last regular-season game (draft-night trades, lapses on June 30) don't count.

Rows that follow a player onto a team that already lists him are one contract: counted once, at the larger figure
(a full-season figure, never a split). Rows with no ledger moves that season stay where they are.
"""
import json
import os
from collections import defaultdict

import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM = gm_path.out()
LEDGER = os.path.join(GM, 'ledger_events.json')
GAMES = os.path.join(GM, 'games.json')


def _team(code, season):
    """Ledger franchise codes -> this pipeline's (NBA) codes. The ledger keeps the 1988-2002 Hornets on New Orleans'
    line; Savant and the salary lists file them as Charlotte."""
    c = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}.get(code, code)
    if c == 'NOP' and season < '2002-03':
        return 'CHA'
    return c


def last_games():
    """{season: {team: date of its last regular-season game}} from GM Savant's game log (regular season only)."""
    g = json.load(open(GAMES))
    return {s: {_team(t, s): max(ds) for t, ds in teams.items() if ds} for s, teams in g.items()}


_MOVES = {}


def player_moves(seasons):
    key = tuple(sorted(seasons))
    if key not in _MOVES:
        _MOVES[key] = _player_moves(seasons)
    return _MOVES[key]


def _player_moves(seasons):
    """{(brid, season): [event, ...]} for moves from July 1 before the season to the league's last regular-season
    game, in the ledger's own order (it is already in date order with same-day bookings in sequence)."""
    lg = last_games()
    window = {s: (f'{int(s[:4])}-07-01', max(lg[s].values())) for s in seasons if s in lg}
    out = defaultdict(list)
    for e in json.load(open(LEDGER)):
        a = e['asset']
        if not a.startswith('player:') or e['kind'] in ('repair', 'opening'):
            continue
        d = e['date']
        # a date belongs to the season whose July 1 - June 30 year holds it
        y = int(d[:4]) if d[5:] >= '07-01' else int(d[:4]) - 1
        s = f'{y}-{str(y + 1)[2:]}'
        if s in window and window[s][0] <= d <= window[s][1]:
            out[(a[7:], s)].append(e)
    return out, lg


def holder_at_last_game(team, events, season, lg):
    """Follow one salary row from `team` through the season's moves. Returns (final team, [what happened])."""
    cur, how = team, []
    i = 0
    while i < len(events):
        e = events[i]
        frm, to = _team(e['from'], season), _team(e['to'], season)
        if frm == cur and e['date'] <= lg[season].get(cur, '9999'):
            if e['kind'] == 'trade':
                if e['date'] > lg[season].get(to, '9999'):
                    break                                  # after the receiver's last game
                how.append({'traded': f'{cur} to {to}', 'date': e['date'], 'tx': e.get('tx'), 'source': e.get('source')})
                cur = to
            elif e['kind'] in ('waive', 'release'):
                nxt = events[i + 1] if i + 1 < len(events) else None
                if nxt and nxt['kind'] == 'claim' and nxt['date'] <= lg[season].get(_team(nxt['to'], season), '9999'):
                    how.append({'waived and claimed': f'{cur} to {_team(nxt["to"], season)}', 'date': nxt['date'],
                                'tx': nxt.get('tx'), 'source': nxt.get('source')})
                    cur = _team(nxt['to'], season)
                    i += 2
                    continue
                how.append({'waived': cur, 'date': e['date'], 'tx': e.get('tx'), 'source': e.get('source'),
                            'note': 'stays on the books as dead money'})
                break
            elif e['kind'] in ('retired',):
                break
        elif to == cur and e['kind'] in ('sign', 're-sign', 'claim') and how:
            break                                          # a new contract with the same team: the old row ended
        i += 1
    return cur, how


def young_minimum_rule(season):
    """Tax only: a 0-1 YOS minimum counts at the 2-YOS minimum (2005: any such player; 2011 on: free agents)."""
    y = int(season[:4])
    return ('tax_young_minimum_2023' if y >= 2023 else 'tax_young_minimum_2017' if y >= 2017 else
            'tax_young_minimum_2011' if y >= 2011 else 'tax_young_minimum_2005' if y >= 2005 else None)


def tax_team_salaries(rows, seasons, yos_scale):
    """{(season, team): {...}} counting each contract at the team holding it at the start of that team's last regular-
    season game. `team_salary` is Team Salary then (amnestied and two-way contracts excluded); `tax_team_salary` adds
    the tax-only rule for 0-1 YOS minimums. yos_scale(season) -> {'0': amount, '1': ..., '2': ...}."""
    moves, lg = player_moves(seasons)
    held = defaultdict(dict)       # (season, team) -> {brid: [amount, [row teams], how, tax amount, tax note]}
    moved_in, moved_out = defaultdict(list), defaultdict(list)
    two_way = defaultdict(list)
    for r in rows:
        s, f, b, v = r['season'], r['team'], r['br_id'], r['cap_hit']
        if not v or r.get('amnesty') or r.get('excluded') or s not in lg:
            continue
        ev = moves.get((b, s), [])
        to, how = holder_at_last_game(f, ev, s, lg) if ev else (f, [])
        signs = [e for e in ev if e['kind'] in ('sign', 're-sign') and _team(e['to'], s) == to]
        if signs and signs[-1].get('contract') == 'two-way':
            two_way[(s, to)].append({'br_id': b, 'player': r['player'], 'amount': v, 'signed': signs[-1]['date'],
                                     'source': signs[-1].get('source'), 'rule': 'two_way_excluded'})
            continue
        tv, tnote = v, None
        rule, yos = young_minimum_rule(s), yos_scale(s) or {}
        if rule and yos.get('2') and v in (yos.get('0'), yos.get('1')):
            fa = any(e['kind'] == 'sign' and e['from'] == 'POOL' for e in signs)
            if rule == 'tax_young_minimum_2005' or fa:
                tv, tnote = yos['2'], {'counts_for_tax': yos['2'], 'salary': v, 'rule': rule}
        prev = held[(s, to)].get(b)
        if prev:
            if v > prev[0]:
                prev[0], prev[3], prev[4] = v, tv, tnote
            prev[1].append(f)
            prev[2] = prev[2] or how
        else:
            held[(s, to)][b] = [v, [f], how, tv, tnote]
        if to != f:
            moved_out[(s, f)].append({'br_id': b, 'player': r['player'], 'amount': v, 'to': to, 'how': how})
            moved_in[(s, to)].append({'br_id': b, 'player': r['player'], 'amount': v, 'from': f, 'how': how})
    out = {}
    for k in set(held) | set(moved_out) | set(two_way):
        ps = held.get(k, {})
        out[k] = {'team_salary': sum(x[0] for x in ps.values()), 'tax_team_salary': sum(x[3] for x in ps.values()),
                  'last_game': lg[k[0]].get(k[1]), 'contracts': len(ps),
                  'moved_in': moved_in.get(k, []), 'moved_out': moved_out.get(k, []), 'two_way_excluded': two_way.get(k, []),
                  'tax_adjustments': [dict(x[4], br_id=b) for b, x in ps.items() if x[4]]}
    return out
