"""complete.py — nothing stays incomplete longer than it has to (Adam, Nov 29 2026).

Runs after build_contracts.py and before anything reads its files. A team's payroll is complete only if every listed
player (Basketball-Reference's team page or ESPN's roster) has a salary. For each one without, in this order:
  two_way        NBA.com records his latest deal there as a two-way (or a conversion to one): $0 on the cap, as the CBA says
  league_list    Basketball-Reference's league-wide list has him on that team (its team page lags)
  hand           Adam's answer (data/payroll_answers.json), tagged hand_checked
  carried        a source dropped a contract we already knew (same player, same team) and no dated record shows him waived,
                 traded or signed again since: the last figure stays, with its own tag and the day it was last seen. Never a
                 figure the CBA gave (below): once no source lists him, what he is owed is not known (Adam, Dec 1 2026)
  cba            the CBA fixes it: a 10-day (always the minimum, Art. II s.9(b)), an Exhibit 10 deal kept past opening night
                 (always a one-year minimum, Art. II s.3(s)), or a deal a source calls a minimum; tag rule_supported.
                 A rest-of-season deal is NOT enough: 36 of 52 of NBA.com's rest-of-season deals with a figure in 2025-26
                 matched the prorated minimum (19 of 49 in 2023-24), so without a source calling it one it is left blank.
What is left is incomplete: the team's total is withheld, the players are named, and the check in the Control Room
(job contracts-complete) is amber, red from the third day. A figure only ESPN has that is another team's dead money was
already taken out (espn_dead_money.py), and nothing here puts it back: no step reads ESPN's salary.

A player who has left (waived) is never carried forward. If we had counted a figure for him, or a roster still lists him,
and no source says what his old team still owes, that team stays incomplete until a source or Adam does. So does a team
that waived a player on a standard deal after opening night when no source lists him at all (Adam, Nov 29 2026: Dalen
Terry, OKC, waived Nov 8): he was paid something, and Team Salary counts it (Art. VII s.4(a)(1)(i)). Two-ways, 10-days
and Exhibit 10s are left out, and so is a player another team claimed, who took his contract with him.

    python3 complete.py      -> data/contracts_current.json and data/team_payroll_2026_27.json rewritten; data/incomplete.json
"""
import copy
import datetime as dt
import gzip
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
SEASON = '2026-27'
RED_AFTER_DAYS = 3
MOVES_MAX_AGE_DAYS = 3          # NBA.com's movement file older than this can't show a waiver: nothing is carried forward
DATA = os.path.join(HERE, 'data')
SLUG = {'hawks': 'ATL', 'celtics': 'BOS', 'nets': 'BKN', 'hornets': 'CHA', 'bulls': 'CHI', 'cavaliers': 'CLE', 'mavericks': 'DAL',
        'nuggets': 'DEN', 'pistons': 'DET', 'warriors': 'GSW', 'rockets': 'HOU', 'pacers': 'IND', 'clippers': 'LAC', 'lakers': 'LAL',
        'grizzlies': 'MEM', 'heat': 'MIA', 'bucks': 'MIL', 'timberwolves': 'MIN', 'pelicans': 'NOP', 'knicks': 'NYK', 'thunder': 'OKC',
        'magic': 'ORL', 'sixers': 'PHI', 'suns': 'PHX', 'blazers': 'POR', 'kings': 'SAC', 'spurs': 'SAS', 'raptors': 'TOR',
        'jazz': 'UTA', 'wizards': 'WAS'}
BR = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
day = dt.date.fromisoformat


# ---------------------------------------------------------------- dated moves
def nba_moves(rows, since='2026-06-01'):
    """NBA.com's player movement as {nba_id: [{date, kind, team, contract}]}."""
    out = {}
    for r in rows:
        d, team = r['TRANSACTION_DATE'][:10], SLUG.get(r.get('TEAM_SLUG'))
        if d < since or not r.get('PLAYER_ID') or not team:
            continue
        t = r['TRANSACTION_DESCRIPTION']
        kind = {'Waive': 'waive', 'Signing': 'sign', 'Trade': 'trade', 'AwardOnWaivers': 'claim', 'ContractConverted': 'convert'}.get(r['Transaction_Type'])
        if not kind:
            continue
        m = re.search(r'to an? ([A-Za-z0-9 -]*?) ?Contract', t)
        c = (m.group(1).strip().lower().replace(' ', '-') if m else '') or None
        out.setdefault(int(r['PLAYER_ID']), []).append({'date': d, 'kind': kind, 'team': team, 'contract': c, 'source': 'NBA.com'})
    return out


def ledger_moves(events, since='2026-06-01'):
    """GM Savant's ledger (Basketball-Reference's transactions) as {br_id: [...]}."""
    out = {}
    for e in events:
        if not e['asset'].startswith('player:') or e['date'] < since:
            continue
        kind = {'sign': 'sign', 're-sign': 'sign', 'waive': 'waive', 'release': 'waive', 'trade': 'trade', 'claim': 'claim', 'retired': 'waive'}.get(e['kind'])
        if not kind:
            continue
        team = e['from'] if kind == 'waive' else e['to']
        c = (e.get('contract') or '').lower().replace(' ', '-') or None
        out.setdefault(e['asset'][7:], []).append({'date': e['date'], 'kind': kind, 'team': BR.get(team, team), 'contract': c, 'source': 'Basketball-Reference'})
    return out


def merge_moves(a, b):
    """One dated list: the two sources' records of one move (same kind and team, within three days) become one, with the
    more specific contract ('rest-of-season' over 'contract'). A waiver sorts before a signing on the same day."""
    vague = {None, 'contract', 'multi-year', ''}
    out = []
    for e in sorted((a or []) + (b or []), key=lambda e: (e['date'], {'waive': 0, 'claim': 1}.get(e['kind'], 2))):
        same = next((x for x in out if x['kind'] == e['kind'] and x['team'] == e['team'] and e['source'] not in x['source']
                     and abs((day(x['date']) - day(e['date'])).days) <= 3), None)
        if same:
            if same['contract'] in vague and e['contract'] not in vague:
                same['contract'] = e['contract']
            same['source'] = 'NBA.com and Basketball-Reference'
            continue
        out.append(dict(e))
    return out


def standing(moves, team):
    """Where the dated record leaves him with this team: {status: 'on'|'left'|'unknown', since, contract, left}."""
    st = {'status': 'unknown', 'since': None, 'contract': None, 'left': None}
    for e in moves:
        if e['kind'] == 'waive' and e['team'] == team:
            st = {'status': 'left', 'since': st['since'], 'contract': st['contract'], 'left': e['date'], 'how': 'waived'}
        elif e['kind'] in ('sign', 'claim', 'trade') and e['team'] == team:
            # a claim or a trade brings the contract he had: an Exhibit 10 stays one
            c = e['contract'] if e['kind'] == 'sign' else next((x['contract'] for x in reversed(moves[:moves.index(e)]) if x['kind'] == 'sign'), None)
            st = {'status': 'on', 'since': e['date'], 'contract': c, 'left': None, 'kind': e['kind']}
        elif e['kind'] == 'convert' and e['team'] == team:
            st = {**st, 'status': 'on', 'contract': e['contract'] or st['contract']}
        elif e['kind'] in ('sign', 'claim', 'trade') and st['status'] != 'left':
            st = {**st, 'status': 'left', 'left': e['date'], 'how': f"now with {e['team']}"}
    return st


def never_here(moves, team, st):
    """The dated records have him with another team, and never on this one: no signing, claim, trade or waiver names it (B660)."""
    return st['status'] == 'left' and st.get('how') != 'waived' and not any(e['team'] == team for e in moves)


def unlisted_waivers(moves, opening):
    """[{team, date, contract, signed}] of a player's waivers after opening night from a standard deal nobody then claimed."""
    out = []
    for i, e in enumerate(moves):
        if e['kind'] != 'waive' or e['date'] <= opening:
            continue
        st = standing(moves[:i], e['team'])
        claimed = any(x['kind'] == 'claim' and x['team'] != e['team'] and 0 <= (day(x['date']) - day(e['date'])).days <= 10 for x in moves[i + 1:])
        if st['contract'] in ('two-way', '10-day', 'exhibit-10') or claimed or any(x['kind'] == 'sign' and x['team'] == e['team'] for x in moves[i + 1:]):
            continue
        out.append({'team': e['team'], 'date': e['date'], 'contract': st['contract'], 'signed': st['since']})
    return out


def nice(d):
    return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(d[5:7]) - 1] + ' ' + str(int(d[8:10]))


# ---------------------------------------------------------------- what the CBA fixes
def ten_day_days(start, games, last_game=None):
    """Days a 10-day covers: the longer of ten days and the span of the team's next three games (Art. II s.9(a)), or None
    while the team's third game from its first day is not on file."""
    g = sorted(d for d in set(games) if d >= start)
    if len(g) < 3:
        return None
    return max(10, (day(g[2]) - day(start)).days + 1)


def cap_yos(E, season, yos, espn_exp, one_year=True):
    """The minimum's cap hit and pay for his years of service, only where our count and ESPN's give the same cap hit (or
    ESPN has none): -> (cap, paid, rules) or None."""
    r = E.minimum_deal(season, yos, one_year)
    if espn_exp is not None and espn_exp != yos and E.minimum_deal(season, espn_exp, one_year).value['cap_hit'] != r.value['cap_hit']:
        return None
    same_pay = espn_exp is None or E.minimum_deal(season, espn_exp, one_year).value['paid'] == r.value['paid']
    return r.value['cap_hit'], r.value['paid'] if same_pay else None, r.rules        # what he is paid only where both counts agree


def cba_figure(E, st, season_days, yos, espn_exp, games, signings, minimum=None):
    """-> {cap_hit, cash, evidence, rules, ended} | {'why_not': text}. `signings`: his signings with the team this season;
    `minimum`: {'date', 'years', 'source'} where a source calls the deal a minimum."""
    s0, s1 = season_days
    total = (s1 - s0).days + 1
    if yos is None:
        return {'why_not': 'his years of service are not on file'}
    served = f"{yos} year{'' if yos == 1 else 's'} of service"
    if st['contract'] == '10-day':
        if any(x['contract'] != '10-day' for x in signings):
            return {'why_not': 'he has had a 10-day and another deal with the team this season, and no source lists them'}
        m = cap_yos(E, SEASON, yos, espn_exp)
        if not m:
            return {'why_not': "our count of his years of service and ESPN's give different minimums"}
        spans = [ten_day_days(x['date'], games) for x in signings]
        if None in spans:
            return {'why_not': "his 10-day's length is not settled (it runs to the team's third game if that is later, and the games are not on file yet)"}
        n = sum(spans)
        last = day(signings[-1]['date']) + dt.timedelta(days=spans[-1] - 1)
        what = f"{len(signings)} 10-day contracts" if len(signings) > 1 else f"10-day contract signed {signings[0]['date']}"
        return {'cap_hit': round(m[0] * n / total), 'cash': m[1] and round(m[1] * n / total), 'last_day': last.isoformat(),
                'rules': ['ten_day_salary', 'minimum_prorated'] + m[2],
                'evidence': f"{what} ({signings[-1]['source']}): the CBA sets its salary at the minimum, {n} of {total} days, with {served}"}
    if st['contract'] == 'exhibit-10' and st['since'] and day(st['since']) <= s0:
        m = cap_yos(E, SEASON, yos, espn_exp)
        if not m:
            return {'why_not': "our count of his years of service and ESPN's give different minimums"}
        return {'cap_hit': m[0], 'cash': m[1], 'rules': ['exhibit_10_minimum'] + m[2],
                'evidence': f"Exhibit 10 contract kept past opening night (on the team since {st['since']}, no waiver or two-way conversion "
                            f"recorded): by the CBA one season at the minimum, with {served}"}
    if minimum and minimum.get('years'):
        m = cap_yos(E, SEASON, yos, espn_exp, minimum['years'] == 1)
        if not m:
            return {'why_not': "our count of his years of service and ESPN's give different minimums"}
        frac, txt = 1.0, 'full season'
        if minimum.get('date') and day(minimum['date']) > s0:
            left = (s1 - day(minimum['date'])).days + 1
            frac, txt = left / total, f'{left} of {total} days'
        return {'cap_hit': round(m[0] * frac), 'cash': m[1] and round(m[1] * frac), 'rules': (['minimum_prorated'] if frac < 1 else []) + m[2],
                'evidence': f"minimum contract ({minimum['source']}), {txt}, with {served}"}
    if st['contract'] == 'rest-of-season':
        return {'why_not': f"signed for the rest of the season on {st['since']}; no source gives its salary, and a rest-of-season deal need not be the minimum"}
    return {'why_not': 'a signing no source gives a salary for yet'}


# ---------------------------------------------------------------- the pass
def _key(c):
    return c.get('nba_id') or c.get('br_id') or c['player']


def _row(c):
    return next((s for s in c['seasons'] if s['season'] == SEASON), None)


def _missing(c):
    s = _row(c)
    return bool(s and s['cap_hit'] is None and not s['two_way'] and not s['dead_money'])


def _set(s, **kw):
    s.update({'verification': kw['tag'], 'marker': None, 'cap_hit': kw['cap_hit'], 'tax_figure': kw['cap_hit'],
              'cash': kw.get('cash') if kw.get('cash') != kw['cap_hit'] else None, 'figure_basis': kw['basis'], 'sources': kw['sources']})
    s['detail'] = {**{k: v for k, v in s['detail'].items() if k not in ('note',)}, **kw['detail']}


def run(contracts, prev, ctx):
    """Fills what can be filled, in place. ctx: {E, today, season_days, moves(c), yos(c), espn_exp(c), games(team), minimum(c),
    league(c, team), answers, moves_fresh, cba_url, prev_incomplete}. -> report (data/incomplete.json's body)."""
    E, today, ans = ctx['E'], ctx['today'], ctx['answers']
    rep = {'filled': [], 'carried': [], 'left': []}
    extra = []                                              # incomplete entries with no row of their own
    here = {(_key(c), c['team']) for c in contracts if not all(s['dead_money'] for s in c['seasons'])}
    owed = {(_key(c), s['team']) for c in contracts for s in c['seasons'] if s['season'] == SEASON and s['dead_money'] and s['cap_hit'] is not None}
    old = {}
    for c in prev:
        s = _row(c)
        if s and s['cap_hit'] and not s['two_way'] and not s['dead_money']:
            old[(_key(c), c['team'])] = c

    def entry(c, team, kind, reason, since=None, short=None):
        # short: the line a reader sees beside the player's name; reason: the whole of it (the Control Room, the report)
        short = short or (f'waived {nice(since)}, what he is still owed not yet reported' if kind == 'left' else 'new deal, salary not yet reported' if since else 'salary not yet reported')
        return {'short': short, 'player': c['player'], 'nba_id': c.get('nba_id'), 'br_id': c.get('br_id'), 'team': team, 'kind': kind, 'reason': reason, 'event': since}

    def hand(c, team):
        return ans.get(f"{team}|{c.get('br_id')}") or ans.get(f"{team}|{c.get('nba_id')}")

    def carry(c, p, why):
        p = copy.deepcopy(p)
        for s in p['seasons']:
            if s['season'] < SEASON:
                continue
            cf = s['detail'].get('carried_forward') or {'last_seen': s.get('as_of'), 'source': ', '.join(x['source'] for x in s['sources']) or s.get('figure_basis')}
            s['detail']['carried_forward'] = {**cf, 'why': why}
        rep['carried'].append({'player': p['player'], 'team': p['team'], 'cap_hit': _row(p)['cap_hit'], 'tag': _row(p)['verification'],
                               **_row(p)['detail']['carried_forward']})
        return p

    def carryable(p, st):
        """The contract we knew may stand: nothing dated shows him gone, and no new signing since it was last seen."""
        seen = (_row(p)['detail'].get('carried_forward') or {}).get('last_seen') or _row(p).get('as_of') or ''
        return ctx['moves_fresh'] and st['status'] != 'left' and not (st.get('kind') == 'sign' and (st['since'] or '') > seen)

    reasons = {}
    for i, c in enumerate(list(contracts)):
        if not _missing(c):
            continue
        s, team, mv = _row(c), c['team'], ctx['moves'](c)
        st = standing(mv, team)
        if st['since']:                          # when and how he joined, as the dated records have it (shown, never a salary)
            c['signed_on'] = {'date': st['since'], 'contract': st['contract']}
        p = old.get((_key(c), team))
        signings = [e for e in mv if e['kind'] == 'sign' and e['team'] == team and e['date'] >= ctx['season_days'][0].isoformat()]
        a = hand(c, team)
        if a:
            _set(s, tag='hand_checked', cap_hit=a['figure'], cash=a.get('cash'), basis=f"hand-checked ({a['reference']})",
                 sources=[{'source': a['reference'], 'value': a['figure'], 'url': a['url']}], detail={'hand_checked': a})
            s['dead_money'] = bool(a.get('dead_money'))
            c['type'] = 'dead money' if s['dead_money'] else c['type']
            rep['filled'].append({'player': c['player'], 'team': team, 'how': 'hand', 'cap_hit': a['figure']})
            continue
        if st['status'] != 'left' and st['contract'] == 'two-way':
            s.update({'two_way': True, 'cap_hit': 0, 'verification': 'cba', 'tax_figure': None, 'figure_basis': None, 'sources': []})
            s['detail'] = {'two_way_pay': ctx['two_way_pay'](st['since']), 'note': 'two-way pay never counts on the cap (Art. VII s.4(j))'}
            c['type'] = 'two-way'
            rep['filled'].append({'player': c['player'], 'team': team, 'how': 'two_way', 'cap_hit': 0})
            continue
        if never_here(mv, team, st) and not p:
            # B660: a roster lists him here, but every dated record has him elsewhere and none has him on this team or waived by it
            # (Porzingis: WAS on ESPN's roster, with GSW since June 30). This team owes him nothing we know of.
            reasons[id(c)] = entry(c, team, 'unlisted', f"a roster lists him on {team}, but the dated records have him {st['how']} since {st['left']}", None,
                                   'listed by one source only, his move not confirmed yet')
            continue
        if st['status'] == 'left' and st['contract'] != '10-day':
            c['left'] = {'date': st['left'], 'how': st['how']}
            reasons[id(c)] = entry(c, team, 'left', f"{st['how']} {st['left']}, and no source says what {team} still owes him"
                                   + (f" (we had counted ${_row(p)['cap_hit']:,})" if p else ''), st['left'],
                                   None if st['how'] == 'waived' else 'no longer with the team, what he is still owed not yet reported')
            continue
        lg = ctx['league'](c, team)
        if lg:
            _set(s, tag='reported', cap_hit=lg['value'], basis='Basketball-Reference league list', sources=[lg], detail={'fallback': 'Basketball-Reference league list (not on its team page)'})
            rep['filled'].append({'player': c['player'], 'team': team, 'how': 'league_list', 'cap_hit': lg['value']})
            continue
        by_rule = p and _row(p).get('figure_basis') == 'CBA minimum scale'        # worked out again each run, not carried (a 10-day ends)
        if p and not by_rule and carryable(p, st):
            contracts[i] = {**carry(c, p, 'the source no longer lists him; no waiver, trade or new signing is on record'), 'espn_id': c.get('espn_id') or p.get('espn_id')}
            continue
        r = cba_figure(E, st, ctx['season_days'], ctx['yos'](c), ctx['espn_exp'](c), ctx['games'](team), signings, ctx['minimum'](c))
        if 'why_not' in r:
            reasons[id(c)] = entry(c, team, 'unlisted', r['why_not'], st['since'], '10-day contract, its length not settled yet' if 'length' in r['why_not'] else None)
            continue
        _set(s, tag='rule_supported', cap_hit=r['cap_hit'], cash=r['cash'], basis='CBA minimum scale',
             sources=[{'source': '2023 CBA', 'value': r['cap_hit'], 'url': ctx['cba_url']}],
             detail={'rule_supported': {'evidence': r['evidence'], 'rules': r['rules'], 'filled': today}})
        if r.get('last_day'):
            c['type'], c['date_signed'], c['last_day'] = '10-day', signings[-1]['date'], r['last_day']
            if r['last_day'] < today:
                c['ended'] = r['last_day']
        elif c['type'] == 'not stated':
            c['type'] = 'minimum'
        c['type_basis'] = 'the signing on record'
        rep['filled'].append({'player': c['player'], 'team': team, 'how': 'cba', 'cap_hit': r['cap_hit'], 'evidence': r['evidence']})

    # contracts we knew that no source lists at all now
    for (k, team), p in old.items():
        if (k, team) in here:
            continue
        mv = ctx['moves'](p)
        st = standing(mv, team)
        if p.get('last_day'):
            # a 10-day is paid in full whether or not a source still lists it, so it is worked out again from its signing on
            # record (Art. II s.9), not carried; without that record it is not known
            sg = [e for e in mv if e['kind'] == 'sign' and e['team'] == team and e['date'] >= ctx['season_days'][0].isoformat()]
            r = cba_figure(E, st, ctx['season_days'], ctx['yos'](p), ctx['espn_exp'](p), ctx['games'](team), sg) if sg else {'why_not': 'its signing is not on record'}
            if 'why_not' in r:
                extra.append(entry(p, team, 'left', f"his 10-day: {r['why_not']}", None, '10-day contract, what it paid not settled yet'))
                continue
            q = copy.deepcopy(p)
            _set(_row(q), tag='rule_supported', cap_hit=r['cap_hit'], cash=r['cash'], basis='CBA minimum scale',
                 sources=[{'source': '2023 CBA', 'value': r['cap_hit'], 'url': ctx['cba_url']}],
                 detail={'rule_supported': {'evidence': r['evidence'], 'rules': r['rules'], 'filled': today}})
            q['last_day'] = r['last_day']
            if q['last_day'] < today:
                q['ended'] = q['last_day']
            contracts.append(q)
        elif st['status'] == 'left' and st.get('how') == 'waived':
            if (k, team) not in owed:
                a = hand(p, team)
                if a:
                    q = copy.deepcopy(p)
                    q['seasons'] = [x for x in q['seasons'] if x['season'] == SEASON]
                    _set(_row(q), tag='hand_checked', cap_hit=a['figure'], cash=a.get('cash'), basis=f"hand-checked ({a['reference']})",
                         sources=[{'source': a['reference'], 'value': a['figure'], 'url': a['url']}], detail={'hand_checked': a})
                    _row(q)['dead_money'] = True
                    q['type'] = 'dead money'
                    contracts.append(q)
                    rep['filled'].append({'player': p['player'], 'team': team, 'how': 'hand', 'cap_hit': a['figure']})
                else:
                    extra.append(entry(p, team, 'left', f"waived {st['left']}, and no source says what {team} still owes him (we had counted ${_row(p)['cap_hit']:,})", st['left']))
        elif st['status'] != 'left' and not any(x[0] == k for x in here) and _row(p).get('figure_basis') == 'CBA minimum scale':
            # the CBA gave his figure because a roster listed him; none does now, so he has most likely been let go (Tony
            # Bradley, UTA: waived Nov 30, on NBA.com's record the next day). A figure nobody lists is never carried.
            extra.append(entry(p, team, 'left', f"no source lists him now and no waiver is on record yet; what {team} owes him is not known "
                               f"(the CBA minimum, ${_row(p)['cap_hit']:,}, was counted while he was listed)", None,
                               'no longer listed, what he is still owed not yet reported'))
        elif st['status'] == 'left' or any(x[0] == k for x in here):
            rep['left'].append({'player': p['player'], 'team': team, 'how': st.get('how') or 'listed with another team'})
        elif carryable(p, st):
            contracts.append(carry(p, p, 'no source lists him now; no waiver, trade or new signing is on record'))
        else:
            extra.append(entry(p, team, 'unlisted', 'no source lists him now, and NBA.com\'s movement is too old (or shows a new signing) to carry his contract forward', None, 'no longer listed by any source'))

    # a waived player's unknown charge stays open until a source or a hand answer settles it
    have = {(_key(e), e['team']) for e in list(reasons.values()) + extra}
    settled = owed | {(_key(c), c['team']) for c in contracts if not _missing(c)}
    named = {(c['player'], c['team']) for c in contracts if not _missing(c)}     # by name too: the entry can hold another man's id (B452)
    for e in ctx['prev_incomplete']:
        k = (_key(e), e['team'])
        if (e['player'], e['team']) in named:
            continue
        if e['kind'] == 'left' and k not in have and k not in settled and not hand(e, e['team']):
            mv = ctx['moves'](e)
            st = standing(mv, e['team'])
            if never_here(mv, e['team'], st) and (e.get('reason') or '').startswith('now with') and 'we had counted' not in e['reason']:     # B660: entered before the rule above
                rep['left'].append({'player': e['player'], 'team': e['team'], 'how': st['how']})
                continue
            if not (e.get('short') or '').startswith('waived') and st['status'] == 'left':     # the record has caught up
                last = next((x for x in mv if x['date'] == st['left'] and x['team'] != e['team']), None)
                if last and last['kind'] in ('claim', 'trade'):                   # his contract went with him: nothing is owed
                    rep['left'].append({'player': e['player'], 'team': e['team'], 'how': st['how']})
                    continue
                if st['how'] == 'waived':
                    e = {**e, **{x: v for x, v in entry(e, e['team'], 'left', f"waived {st['left']}, and no source says what {e['team']} still owes him", st['left']).items() if x in ('short', 'reason')}}
            extra.append({x: e.get(x) for x in ('short', 'player', 'nba_id', 'br_id', 'team', 'kind', 'reason')})

    # waived after opening night on a standard deal, and listed nowhere: no row, no dead money, no figure we ever counted
    have = {(_key(e), e['team']) for e in list(reasons.values()) + extra}
    rows = {(_key(c), c['team']) for c in contracts}
    for w in ctx.get('waivers', ()):
        k = (_key(w), w['team'])
        if k not in have and k not in rows and k not in owed and not hand(w, w['team']):
            extra.append({**entry(w, w['team'], 'left', f"waived {w['date']} ({(w['contract'] or 'standard').replace('-', ' ')} deal"
                                  + (f" signed {w['signed']}" if w['signed'] else '') + '), and no source lists him or what is still owed', w['date']), 'from_event': True})
        elif k not in have and k not in rows and k not in owed:
            a = hand(w, w['team'])
            contracts.append({'player': w['player'], 'nba_id': w.get('nba_id'), 'id_matched_by': 'NBA.com player movement', 'br_id': w.get('br_id'), 'espn_id': None,
                              'team': w['team'], 'type': 'dead money', 'type_basis': 'hand check', 'date_signed': None, 'years': None, 'total_value_reported': None,
                              'sign_and_trade': False, 'how_signed': None, 'guaranteed_remaining': None, 'contract_check': None,
                              'events': [{'kind': 'waived', 'date': w['date']}],
                              'seasons': [{'season': SEASON, 'team': w['team'], 'cap_hit': a['figure'], 'cash': a.get('cash'), 'option': None, 'guarantee': None,
                                           'dead_money': True, 'two_way': False, 'verification': 'hand_checked', 'marker': None,
                                           'sources': [{'source': a['reference'], 'value': a['figure'], 'url': a['url']}], 'as_of': today,
                                           'figure_basis': f"hand-checked ({a['reference']})", 'tax_figure': a['figure'], 'detail': {'hand_checked': a}}]})
            rep['filled'].append({'player': w['player'], 'team': w['team'], 'how': 'hand', 'cap_hit': a['figure']})

    was = {(_key(e), e['team']): e for e in ctx['prev_incomplete']}
    teams = {}
    for e in list(reasons.values()) + extra:
        o = was.get((_key(e), e['team']))
        ev = e.pop('event', None)
        fe = e.pop('from_event', False)
        # first missing: as recorded; else the day of the signing, if it came after the last build; else today
        since = (o or {}).get('since') or (ev if fe or (ev and ev >= ctx['prev_as_of'] and e['kind'] == 'unlisted') else None) \
            or (ctx['prev_as_of'] if (_key(e), e['team']) in ctx['prev_missing'] else today)
        e.update(since=since, days=(day(today) - day(since)).days)
        teams.setdefault(e['team'], []).append(e)
    rep['teams'] = {t: sorted(v, key=lambda e: e['player']) for t, v in sorted(teams.items())}
    rep['status'] = status(rep['teams'])
    return rep


def status(teams):
    """The Control Room's light: ok, warning (a team is incomplete), failure (one has been for three days)."""
    worst = max((e['days'] for v in teams.values() for e in v), default=None)
    return 'success' if worst is None else 'failure' if worst >= RED_AFTER_DAYS else 'warning'


def line(rep):
    """One line for the Control Room and the nightly report."""
    if not rep['teams']:
        t = 'every team is complete'
    else:
        n = len(rep['teams'])
        t = f"{n} team{'s' if n > 1 else ''} incomplete: " + '; '.join(
            f"{team} ({', '.join(e['player'] + ' ' + str(e['days']) + 'd' for e in v)})" for team, v in rep['teams'].items())
    return t + f" | {len(rep['filled'])} filled, {len(rep['carried'])} carried forward"


def head(name):
    """The last published version of a data file (git HEAD): what the run before this one knew. A run that stopped halfway
    can't lose a carried contract this way."""
    r = subprocess.run(['git', 'show', f'HEAD:./data/{name}'], cwd=HERE, capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def main():
    import contextlib
    import io
    import gm_path
    import build_contracts as B
    cur = json.load(open(os.path.join(DATA, 'contracts_current.json')))
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    today = dt.date.today().isoformat()
    prev = head('contracts_current.json') or {'contracts': [], 'as_of': today}
    mf = gm_path.out('facts', 'nba_movement.json.gz')
    mrows, levents = json.load(gzip.open(mf)), json.load(open(gm_path.out('ledger_events.json')))
    nm, lm = nba_moves(mrows), ledger_moves(levents)
    age = (dt.datetime.now() - dt.datetime.fromtimestamp(os.path.getmtime(mf))).total_seconds() / 86400
    raw = json.load(open(B.RAW))
    brid, exp = {}, {}
    for r in T.HIST:
        if r.get('nba_id') and not str(r['br_id']).startswith('name:'):
            brid[r['nba_id']] = r['br_id']
    for c in prev['contracts'] + cur['contracts']:
        if c.get('nba_id') and c.get('br_id'):
            brid[c['nba_id']] = c['br_id']
    for r in raw['espn'].values():
        for a in r.get('athletes', []):
            exp[a['espn_id']] = a.get('experience')
    b_of = lambda c: c.get('br_id') or brid.get(c.get('nba_id'))
    G = json.load(open(gm_path.out('games.json'))).get(SEASON, {})
    sched = raw.get('schedule') or {}
    inv = {v: k for k, v in BR.items()}
    s0, s1 = (day(x) for x in T.CAL27['regular_season'])

    def league(c, team):
        rows = (raw.get('br_league') or {}).get('players', {}).get(b_of(c) or '') or []
        v = next((r['seasons'].get(SEASON) for r in rows if r['team'] == team), None)
        return {'source': 'Basketball-Reference', 'value': v, 'url': raw['br_league']['url']} if v else None

    def minimum(c):
        e = next((e for e in c.get('events') or [] if e['kind'] == 'minimum'), None)
        if e:
            return {'date': e.get('date'), 'years': e.get('years'), 'source': 'Basketball-Reference'}
        r = B.REPORTED_SIGNING.get(b_of(c) or '')
        if r and r.get('minimum_deal') and r['team'] == c['team']:
            return {'date': r['signed'], 'years': r.get('years') or 1, 'source': 'reported: ' + r['sources'][0]}
        return None

    def two_way_pay(since):
        full = round(0.5 * T.TH[SEASON]['minimum_scale']['yos']['0'])
        d = day(since) if since else s0
        return full if d <= s0 else round(full * ((s1 - d).days + 1) / ((s1 - s0).days + 1))

    # a deal waived this season can have been signed years ago, so its type is looked for further back
    long_n, long_l = nba_moves(mrows, '2021-07-01'), ledger_moves(levents, '2021-07-01')
    names = {int(r['PLAYER_ID']): m.group(1) for r in mrows if r['Transaction_Type'] == 'Waive' and r.get('PLAYER_ID')
             for m in [re.search(r'waived (?:guard|forward|center|guard-forward|forward-center|forward-guard|center-forward)?\s*(.+?)\.$', r['TRANSACTION_DESCRIPTION'])] if m}
    waivers = [{'player': names.get(i, str(i)), 'nba_id': i, 'br_id': brid.get(i), **w} for i, mv in sorted(long_n.items())
               for w in unlisted_waivers(merge_moves(mv, long_l.get(brid.get(i) or '')), s0.isoformat())]
    af = os.path.join(DATA, 'payroll_answers.json')
    old_inc = head('incomplete.json') or {'teams': {}}
    ctx = {'E': T.E, 'today': today, 'waivers': waivers, 'season_days': (s0, s1), 'moves_fresh': age <= MOVES_MAX_AGE_DAYS,
           'moves': lambda c: merge_moves(nm.get(c.get('nba_id')), lm.get(b_of(c) or '')),
           'yos': lambda c: T.yos(b_of(c)) if b_of(c) else None, 'espn_exp': lambda c: exp.get(c.get('espn_id')),
           'games': lambda t: sorted(set(G.get(t) or G.get(inv.get(t, t)) or []) | set(sched.get(t) or [])),
           'minimum': minimum, 'league': league, 'two_way_pay': two_way_pay,
           'answers': json.load(open(af))['seasons'].get(SEASON, {}) if os.path.exists(af) else {},
           'cba_url': T.TH[SEASON]['minimum_scale']['source']['url'],
           'prev_incomplete': [e for v in old_inc['teams'].values() for e in v], 'prev_as_of': prev.get('as_of') or today,
           'prev_missing': {(_key(c), c['team']) for c in prev['contracts'] if _missing(c)}}
    rep = run(cur['contracts'], prev['contracts'], ctx)
    json.dump(cur, open(os.path.join(DATA, 'contracts_current.json'), 'w'), indent=1)
    B.team_totals(cur['contracts'], rep['teams'])
    body = {'season': SEASON, 'as_of': today, 'moves_through': max((e['date'] for v in nm.values() for e in v), default=None),
            'moves_read': dt.datetime.fromtimestamp(os.path.getmtime(mf)).date().isoformat(), 'red_after_days': RED_AFTER_DAYS, **rep, 'line': line(rep)}
    json.dump(body, open(os.path.join(DATA, 'incomplete.json'), 'w'), indent=1)
    print(line(rep))


if __name__ == '__main__':
    main()
