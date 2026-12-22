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


FACTS = os.path.join(GM, 'facts')
# 2019-20's schedule ended Apr 15 2020; the season was suspended Mar 11 and its last eight teams played on in August.
# A contract's days are the schedule's (Art. I "Regular Season"), so a conversion in it is prorated over the scheduled
# season, not the 298 days to the last bubble game. (REVIEW, B66: the one season where the two differ.)
SCHEDULED_END = {'2019-20': '2020-04-15'}


def season_span(season):
    """(first, last) day of the regular season, league-wide, from GM Savant's game log (2019-20: the scheduled end)."""
    g = json.load(open(GAMES)).get(season) or {}
    ds = [d for v in g.values() for d in v]
    return (min(ds), SCHEDULED_END.get(season, max(ds))) if ds else (None, None)


_CONV = None
MIN_CONVERSIONS = 150


def conversions():
    """{(brid, season, team): date} from Basketball-Reference's "converted X from a two-way contract to a regular
    contract" lines (GM Savant's parsed transaction pages, facts/tx_<year>.json.gz; 165 from 2018-19 to Dec 2026).
    The ledger has no conversion event, so before B66 a converted player stayed a two-way player all season."""
    global _CONV
    if _CONV is None:
        import glob
        import gzip
        out = {}
        for f in sorted(glob.glob(os.path.join(FACTS, 'tx_*.json.gz'))):
            for r in json.load(gzip.open(f)):
                p = r.get('parsed') or {}
                if p.get('kind') != 'convert' or p.get('approx') or not p.get('from') or not p.get('date'):
                    continue
                y = int(p['season_end'])
                s = f'{y - 1}-{str(y)[2:]}'
                for pl in p.get('players') or []:
                    k = (pl['id'], s, _team(p['from'], s))
                    out[k] = min(out.get(k, p['date']), p['date'])
        if len(out) < MIN_CONVERSIONS:              # missing or cut-short transaction pages: never a quiet return to pre-B66
            raise SystemExit(f'season_end: {len(out)} dated two-way conversions in {FACTS}/tx_*.json.gz, expected at least '
                             f'{MIN_CONVERSIONS} (163 at Dec 9, 2026): are GM Savant\'s transaction facts there?')
        _CONV = out
    return _CONV


def share_of_season(start, end, season):
    """The share of the regular season's days from `start` to `end` (both inclusive, clipped to the season)."""
    import datetime as dt
    first, last = season_span(season)
    if not first:
        return 1.0
    a, b = max(start, first), min(end, last)
    d = lambda x: dt.date.fromisoformat(x)
    return max(0, (d(b) - d(a)).days + 1) / ((d(last) - d(first)).days + 1) if a <= b else 0.0


def guarantee_day(season):
    """The league-wide guarantee date: a contract still held on Jan 10 of the season's second year is guaranteed for the
    rest of the season. (Seasons with a moved date, 2011-12 and 2020-21, have no conversion waived before it in the data.)"""
    return f'{int(season[:4]) + 1}-01-10'


BELOW_MIN_BOUND = 2      # x the largest minimum for the days: above it, a figure below every minimum is a full season's
                         # (REVIEW Q13.6: 1 would also prorate six figures of $2.9M-$5.5M a season, Goodwin and Watkins)


def converted_amount(amount, conv, season, waived=None, next_salary=None, scale=()):
    """What a converted two-way player's standard deal counts in Team Salary (B66), and why.

    The deal counts from the conversion (opening night if earlier) to the season's end, as a deal signed after the season
    starts is prorated (minimum_prorated). Waived by Jan 7 (so he clears waivers before the Jan 10 guarantee date), only
    to two days after the waiver (waivers clear in 48 hours); waived later, the rest of the season stays on the books:
    Joshua Primo, LAC 2023-24, waived Apr 13, his whole prorated minimum counted, and LAC's computed bill then matches the
    published $142.4M. `scale`: the season's first-year minimum salaries, one by years of service (a converted player
    signs a new deal, so a later year of a multi-year minimum cannot be his).

    The figure on file is sometimes the days already (ESPN's and Basketball-Reference's cap hit: Primo, $1,764,341 = the
    3-YOS minimum x 152/174), sometimes prorated to the season's end though he was waived first (Skylar Mays, POR 2023-24,
    $1,799,163 = the 2-YOS minimum x 155/174, waived Jan 6), and sometimes the full season's (Jeff Dowtin Jr., PHI 2023-24,
    $2,324,653 for ten days). It is the days already when it is a first-year minimum for them (to two days' pay either
    way), or below the season's lowest full-season minimum and no more than twice what the largest minimum pays for those
    days (no full season pays that little: Jordan Goodwin's $900,000, WAS 2022-23; but $1,000,000 for Kenneth Lofton Jr.'s
    last two days of 2022-23 would be $87M a season, so it is a full season's figure), or no more than 1.1 x that share of his next
    season's salary. Prorated to the season's end but waived first, it is cut to the waiver. Otherwise it is a full
    season's and is prorated here. Never prorated twice (review of #145)."""
    import datetime as dt
    first, last = season_span(season)
    days = (dt.date.fromisoformat(last) - dt.date.fromisoformat(first)).days + 1 if first else 170
    f_end = share_of_season(conv, '9999-12-31', season)
    if f_end <= 0:
        if season in SCHEDULED_END:
            # converted after the scheduled end: 2019-20's restart, whose days are not on this calendar. The figure on
            # file counts as it is (Luguentz Dort, OKC; REVIEW Q13.5)
            return amount, 'on file (converted after the scheduled end of the season)'
        return 0, 'converted after the season'
    end = '9999-12-31'
    if waived and dt.date.fromisoformat(waived) + dt.timedelta(days=2) < dt.date.fromisoformat(guarantee_day(season)):
        end = (dt.date.fromisoformat(waived) + dt.timedelta(days=2)).isoformat()
    f = share_of_season(conv, end, season)
    if f >= 1:
        return amount, 'whole season'
    cut = ' (to his waiver)' if end != '9999-12-31' else ''
    tol = lambda m: 2 * m / days + 5
    days_min = lambda share: any(abs(amount - m * share) <= tol(m) for m in scale)
    if days_min(f):
        return amount, 'on file, already prorated (a minimum for the days)'
    if cut and days_min(f_end):
        return round(amount * f / f_end), f'on file prorated to the season\'s end, cut to his waiver: {f / f_end:.3f} of it'
    if scale and amount < min(scale) and amount <= BELOW_MIN_BOUND * max(scale) * f + tol(max(scale)):
        return amount, 'on file, already prorated (below any full-season minimum)'
    if next_salary and amount <= 1.1 * f * next_salary:
        return amount, "on file, already prorated (next season's salary for the days)"
    return round(amount * f), f'prorated here: {f:.3f} of the season' + cut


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


def tax_team_salaries(rows, seasons, yos_scale, scale=None):
    """{(season, team): {...}} counting each contract at the team holding it at the start of that team's last regular-
    season game. `team_salary` is Team Salary then (amnestied and two-way contracts excluded); `tax_team_salary` adds
    the tax-only rule for 0-1 YOS minimums. yos_scale(season) -> {'0': amount, '1': ..., '2': ...}; scale(season) -> every
    minimum-scale amount of the season (B66: telling a prorated figure on file from a full-season one)."""
    nxt = defaultdict(int)                 # (brid, season) -> his salary the season after (B66), the larger if two rows
    for r in rows:
        y = int(r['season'][:4]) - 1
        k = (r['br_id'], f'{y}-{str(y + 1)[2:]}')
        nxt[k] = max(nxt[k], r['cap_hit'] or 0)
    next_salary = nxt
    moves, lg = player_moves(seasons)
    held = defaultdict(dict)       # (season, team) -> {brid: [amount, [row teams], how, tax amount, tax note]}
    moved_in, moved_out = defaultdict(list), defaultdict(list)
    two_way = defaultdict(list)
    converted = defaultdict(list)
    conv = conversions()
    for r in rows:
        s, f, b, v = r['season'], r['team'], r['br_id'], r['cap_hit']
        if not v or r.get('amnesty') or r.get('excluded') or s not in lg:
            continue
        ev = moves.get((b, s), [])
        to, how = holder_at_last_game(f, ev, s, lg) if ev else (f, [])
        signs = [e for e in ev if e['kind'] in ('sign', 're-sign') and _team(e['to'], s) == to]
        if signs and signs[-1].get('contract') == 'two-way':
            # B66: a two-way deal converted to a standard one (dated by Basketball-Reference, after this signing and by
            # the team's last game) counts from the conversion: the standard deal's salary for the days left. With no
            # dated conversion the row stays out, as before (some two-way rows carry a full-season figure with no
            # conversion behind them: Culver, ATL 2022-23).
            cd = conv.get((b, s, to)) or conv.get((b, s, f))
            if not (cd and signs[-1]['date'] <= cd <= lg[s].get(to, '9999')):
                two_way[(s, to)].append({'br_id': b, 'player': r['player'], 'amount': v, 'signed': signs[-1]['date'],
                                         'source': signs[-1].get('source'), 'rule': 'two_way_excluded'})
                continue
            wv = next((e['date'] for e in ev if e['kind'] in ('waive', 'release') and _team(e['from'], s) == to
                       and cd <= e['date'] <= lg[s].get(to, '9999')), None)
            full = v
            v, why = converted_amount(v, cd, s, wv, (next_salary or {}).get((b, s)), (scale or (lambda _s: ()))(s))
            was_conv = True
            converted[(s, to)].append({'br_id': b, 'player': r['player'], 'amount_on_file': full, 'counted': v,
                                       'converted': cd, 'waived': wv, 'basis': why, 'rule': 'two_way_converted'})
            if not v:
                continue
        else:
            was_conv = False
        tv, tnote = v, None
        rule, yos = young_minimum_rule(s), yos_scale(s) or {}
        # a converted deal counts at its own amount: whether the young-minimum rule reaches a conversion is open (REVIEW)
        if rule and yos.get('2') and not was_conv and v in (yos.get('0'), yos.get('1')):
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
    for k in set(held) | set(moved_out) | set(two_way) | set(converted):
        ps = held.get(k, {})
        out[k] = {'team_salary': sum(x[0] for x in ps.values()), 'tax_team_salary': sum(x[3] for x in ps.values()),
                  'last_game': lg[k[0]].get(k[1]), 'contracts': len(ps),
                  'books': {b: {'amount': x[0], 'tax_amount': x[3], 'listed': x[1], 'how': x[2]} for b, x in ps.items()},      # who is counted (gm/taxline.py)
                  'moved_in': moved_in.get(k, []), 'moved_out': moved_out.get(k, []), 'two_way_excluded': two_way.get(k, []),
                  'two_way_converted': converted.get(k, []),
                  'tax_adjustments': [dict(x[4], br_id=b) for b, x in ps.items() if x[4]]}
    return out
