"""gm_contracts.py — the one function that decides which seasons belong to which contract (NBA GM Savant 1.2.0).

    python3 gm_contracts.py     -> data/gm_feed/signed_contracts.json.gz, out/contracts_check.txt (the invariants)

Everything that needs a contract's seasons reads build(): the market model and the cost grades (gm_market, gm_model),
years of control (gm_feed.control), salary_cost (GM Savant's salary_slots) and the Contract tab's links to GM Savant.

A player's salaries are split, season by season and in order, into contracts: every team-season salary row belongs to
exactly one. (Until 1.1.0 each signing grew its own list of seasons forward and never looked at the player's next
signing, so a season could sit in two contracts: Tre Jones's 2025-26 in Chicago was in both his 2023 Spurs contract and
his 2025 Bulls contract.) A contract
  - starts in its first season (an extension: the season its terms start, after the contract it extends);
  - runs its length as signed where a record has it: Basketball-Reference's note on a current contract, Hoops Rumors'
    extension tracker, the length in ESPN's transaction, data/signed_terms.json; else as the salaries show;
  - follows the player through a trade (Adam, Nov 29);
  - ends at the earliest of its signed length, a declined option (the next signing says so), the player's next signing
    with any team, a waiver or release (what is left is dead money, not seasons; a claim starts the claiming team's own
    record), the end of a rookie-scale term, or a step in pay no one contract allows.
Seasons run through the last one under contract today, player and team options included.

A step in pay marks a new contract only where one can be read: from 1999-00 (the first agreement held here whose raise
limit a jump can be read against), never inside a rookie deal, never between two salaries under 2.5% of the cap (the
minimum scale rises with service faster than any raise limit, and second-round deals step up with it), and against a
first season signed after opening night only once that season is put on a full-season footing.
"""
import contextlib
import datetime as dt
import gzip
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DATA = os.path.join(HERE, 'data')
OUT = os.path.join(DATA, 'gm_feed')
FILE = os.path.join(OUT, 'signed_contracts.json.gz')
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
RAISES_FROM = '1999-00'
SMALL = 0.025                      # of the cap: below it a step in pay is the minimum scale's, not a new contract's
NOT_A_CONTRACT = ('10-day', 'two-way')
MOVES = ('trade', 'sale', 'expansion')
TMAP = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX', 'NJN': 'BKN', 'SEA': 'OKC', 'VAN': 'MEM', 'NOH': 'NOP', 'NOK': 'NOP', 'CHH': 'CHA',
        'WSB': 'WAS', 'KCK': 'SAC', 'SDC': 'LAC'}
WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7}


def nxt(s, k=1):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def tm(code, date=None):
    """GM Savant's franchise codes -> the salary files': the Charlotte Hornets of 1988-2002 are CHA there, NOP on the ledger."""
    c = TMAP.get(code, code)
    return 'CHA' if c == 'NOP' and date and date < '2002-07-01' else c


def cap(s):
    return ((TH.get(s) or {}).get('salary_cap') or {}).get('value')


def step_ok(a, b):
    """A year-to-year step one contract allows: raises and decreases are limited to 8% (Art. VII s.5(a)), more in earlier
    agreements; 15% leaves room for bonuses and figures from different sources (Nikola Jokic 2018: a legal 8% raise reads
    +11.2% between an ESPN and a Basketball-Reference season)."""
    return abs(b / a - 1) <= 0.15


def max_term(con):
    """The longest this contract can be: Art. IX s.1-2 of each agreement (cba_rules max_term_*): 7 seasons from 1995-96 and 6 with
    a new team from 1999-00; 6 and 5 from 2005-06; 5 and 4 from 2011-12. Extensions keep the longer term. None before 1995-96."""
    s = con['start']
    if s < '1995-96':
        return None
    new = con['ledger_kind'] == 'sign' and con['kind'] == 'signing'
    if s < '1999-00':
        return 7
    if s < '2005-06':
        return 6 if new else 7
    if s < '2011-12':
        return 5 if new else 6
    return 4 if new else 5


class Builder:
    def __init__(self, T):
        self.T = T
        self.days = T.SEASON_DAYS
        self.dead_unmarked = defaultdict(set)     # pay read as dead money with no mark in the salary files: (season, team, pay, why)
        self.cut = set()
        self.events = {b: sorted(({**e, 'from': tm(e['from'], e['date']), 'to': tm(e['to'], e['date'])} for e in v), key=lambda e: e['date'])
                       for b, v in T.LEDGER.items()}
        self.cur = defaultdict(list)
        for c in T.CUR['contracts']:
            if c.get('br_id'):
                self.cur[c['br_id']].append(c)
        self.ext, self.snt = defaultdict(list), defaultdict(list)
        p = os.path.join(T.GM, 'gm_decisions.json')
        if os.path.exists(p):
            for d in json.load(open(p)):
                if d['type'] == 'extension' and str(d.get('asset', '')).startswith('player:'):
                    self.ext[d['asset'][7:]].append((d['agreed'], tm(d['team'], d['agreed'])))
                elif d['type'] == 'sign-and-trade':
                    for a in (d.get('in') or []) + (d.get('out') or []):
                        if str(a).startswith('player:'):
                            self.snt[a[7:]].append(d['agreed'])
        self.terms = defaultdict(list)
        for x in json.load(open(os.path.join(DATA, 'signed_terms.json')))['terms']:
            self.terms[x['br_id']].append(x)
        self.espn = self._espn_lengths()

    def _espn_lengths(self):
        """Lengths ESPN's transactions state ("to a three-year contract"), by player name and date."""
        out = defaultdict(list)
        p = os.path.join(self.T.GM, 'espn_tx.json')
        names = defaultdict(set)
        for b, rs in self.T.HIST_BY.items():
            names[rs[0]['player'].lower()].add(b)
        for e in json.load(open(p)) if os.path.exists(p) else []:
            for part in re.split(r';|\.\s', e['text']):
                m = re.search(r'\b(one|two|three|four|five|six|seven)-year\b.*\b(contract|deal|extension)', part, re.I) \
                    or re.search(r'(contract|deal|extension)\b.*\b(one|two|three|four|five|six|seven)-year', part, re.I)
                if not m or re.search(r'coach|manager|president|offer sheet', part, re.I):
                    continue
                n = re.search(r'\b(one|two|three|four|five|six|seven)-year', part, re.I).group(1).lower()
                hit = [b for nm, bs in names.items() if nm in part.lower() for b in bs]
                if len(hit) == 1:
                    out[hit[0]].append((e['date'], WORDS[n]))
        return out

    # ------------------------------------------------------------------ calendar
    def effective(self, date):
        """The first season a signing on that date can pay: after the regular season's last game, the next one."""
        y = int(date[:4]) if date[5:7] >= '07' else int(date[:4]) - 1
        s = f'{y}-{str(y + 1)[2:]}'
        d = self.days.get(s)
        if date[5:7] < '07' and date > (d[1] if d and s != self.T.SEASON else f'{y + 1}-04-20'):
            s = nxt(s)
        # a season pushed past June 30 (2019-20, 2020-21): its own signings end at its last game
        p = nxt(s, -1)
        if date[5:7] >= '07' and p in self.days and date <= self.days[p][1]:
            s = p if date <= self.days[p][1] else s
        return s

    def opener(self, s):
        return self.days[s][0] if s in self.days else f'{s[:4]}-10-20'

    def end(self, s):
        return self.days[s][1] if s in self.days and s != self.T.SEASON else f'{int(s[:4]) + 1}-04-15'

    # ------------------------------------------------------------------ one player's salary rows
    def cells(self, b):
        out = []
        for r in self.T.HIST_BY.get(b, []):
            d = r.get('detail') or {}
            # dead money is not a season, unless he was let go during that very season: the contract ran until then (Russell
            # Westbrook 2022-23, played for the Lakers, traded to Utah in February and waived there)
            w = (d.get('dead_money') or {}).get('waived') or ''
            during = bool(w) and r['season'] < self.T.SEASON and self.opener(r['season']) <= w <= self.end(r['season'])
            if r['cap_hit'] and (not d.get('dead_money') or during) and not d.get('two_way'):
                out.append({'season': r['season'], 'team': r['team'], 'pay': r['cap_hit'], 'row': r, 'let_go': w if during else None})
        for c in self.cur.get(b, []):
            for x in c['seasons']:
                if x['season'] >= self.T.SEASON and x['cap_hit'] and not x['dead_money'] and not x['two_way']:
                    out.append({'season': x['season'], 'team': x.get('team') or c['team'], 'pay': x['cap_hit'], 'row': x, 'option': x.get('option')})
        seen, u = set(), []
        ev = self.events.get(b, [])
        for c in out:
            if (c['season'], c['team']) in seen:
                continue
            seen.add((c['season'], c['team']))
            a, z = f"{c['season'][:4]}-07-01", f"{int(c['season'][:4]) + 1}-06-30"
            c['joined'] = max([e['date'] for e in ev if e['to'] == c['team'] and a <= e['date'] <= z] or ['0'])
            # pay from a team that had let him go before the season and never took him back is dead money, marked or not
            # (Michael Finley: waived by Dallas in Aug 2005 under the amnesty, paid by it through 2007-08)
            left = max([e['date'] for e in ev if e['kind'] in ('waive', 'release') and e['from'] == c['team'] and e['date'] < self.opener(c['season'])] or ['0'])
            back = max([e['date'] for e in ev if e['to'] == c['team'] and e['date'] <= z] or ['0'])
            if (left > back or (c['row'].get('detail') or {}).get('amnesty')) and c['season'] < self.T.SEASON:
                self.dead_unmarked[b].add((c['season'], c['team'], c['pay'], left))
                continue
            u.append(c)
        return sorted(u, key=lambda c: (c['season'], c['joined']))

    def path(self, b, a, t, d0, d1):
        """The trades that carried his contract from team a (after d0) to team t by d1, or None."""
        if a == t:
            return []
        cur, hops = a, []
        for e in self.events.get(b, []):
            if e['date'] < d0 or e['date'] > d1:
                continue
            if e['kind'] in MOVES and e['from'] == cur:
                cur = e['to']
                hops.append(e)
                if cur == t:
                    return hops
        return None

    def rookie(self, b):
        T = self.T
        if b not in T.FIRST_PICK:
            return []
        hist = [{'season': c['season'], 'team': c['team'], 'cap_hit': c['pay']} for c in self.cells(b)]
        rk = T.rookie_deal(b, hist)
        if not rk or 'seasons' not in rk:
            return []
        ss = [x for x, _, _ in rk['seasons']]
        # the last option year can be paid past 120% of the scale (bonuses: Kyrie Irving 2014-15): still the rookie deal, unless
        # he signed for it and no step follows
        pay = {}
        for c in hist:
            pay[c['season']] = pay.get(c['season'], 0) + c['cap_hit']
        while len(ss) < rk['term'] and nxt(ss[-1]) in pay and len(ss) >= 2 and 0.9 <= pay[nxt(ss[-1])] / pay[ss[-1]] <= 1.9:
            s1 = nxt(ss[-1])
            signed = any(e['kind'] in ('sign', 're-sign') and e.get('contract') not in NOT_A_CONTRACT and self.effective(e['date']) == s1 for e in self.events.get(b, []))
            if signed and not (nxt(s1) in pay and pay[nxt(s1)] / pay[s1] > 1.3):
                break
            ss.append(s1)
        return ss

    def records(self, b):
        """Current contracts whose length is on file, laid end to end from the last season listed: {first season:
        {'years', 'date', 'total', 'kind', 'source'}}. Basketball-Reference's note on an extension carries no length, and
        on a contract that followed an extension its own (Joel Embiid, Sept 19, 2024, three years from 2026-27)."""
        out = {}
        for c in self.cur.get(b, []):
            if c['type'] in ('dead money', 'two-way', '10-day'):
                continue
            ss = [x['season'] for x in c['seasons'] if x['cap_hit'] and not x['dead_money'] and not x['two_way']]
            if not ss:
                continue
            last = max(ss)
            chk = c.get('contract_check') or {}
            evs = [e for e in c.get('events') or [] if e['kind'] in ('contract', 'minimum', 'extension', 'rookie_scale') and e.get('date')]
            evs.sort(key=lambda e: e['date'], reverse=True)
            if chk.get('starts') and chk.get('years'):
                m = re.search(r'(\d{4})-\d{2}-nba-contract-extension-tracker', chk.get('url') or '')
                win = (f'{m.group(1)}-06-15', f'{int(m.group(1)) + 1}-06-30') if m else ('0', '9')
                signed = self.T.extension_signed(c.get('events'), chk) or next((e['date'] for e in evs if e['kind'] == 'extension' and win[0] <= e['date'] <= win[1]), None) \
                    or max((d for d, _ in self.ext.get(b, []) if win[0] <= d <= win[1]), default=None)
                if nxt(chk['starts'], chk['years'] - 1) <= last or chk['starts'] > last:
                    if chk['starts'] <= last:
                        out[chk['starts']] = {'years': chk['years'], 'date': signed, 'total': chk.get('reported_total') or None, 'kind': 'extension',
                                              'source': chk.get('url'), 'team': None}
                        last = nxt(chk['starts'], -1)
                evs = [e for e in evs if e['date'] != signed]
            pays = {x['season']: x['pay'] for x in self.cells(b)}
            for e in evs:
                if not e.get('years') or last < self.T.SEASON and not out:
                    continue
                st = nxt(last, -(e['years'] - 1))
                # an extension's note, with its last season already replaced by the next extension (Donovan Mitchell, July 2024:
                # three seasons from 2025-26, the third an option he declined): it starts at the step, not a season early
                q = st
                while q < last:
                    if q in pays and nxt(q) in pays and pays[q] > SMALL * (cap(q) or 1e12) and not step_ok(pays[q], pays[nxt(q)]):
                        st = nxt(q)
                    q = nxt(q)
                if e['kind'] == 'rookie_scale' or st < self.effective(e['date']) or int(st[:4]) - int(self.effective(e['date'])[:4]) > 2:
                    break                                   # the note's length does not fit the seasons listed: not used
                out[st] = {'years': e['years'], 'date': e['date'], 'total': e.get('total_reported'), 'source': 'Basketball-Reference note', 'team': None,
                           'kind': 'extension' if e['kind'] == 'extension' or st > self.effective(e['date']) else 'contract'}
                last = nxt(st, -1)
                break
        for x in self.terms.get(b, []):
            if x.get('starts') and x['starts'] not in out:
                out[x['starts']] = {'years': x['years'], 'date': x['signed'], 'total': x.get('total'), 'source': x['sources'][0], 'team': x['team'], 'past': True,
                                    'kind': 'extension' if x['starts'] > self.effective(x['signed']) else 'contract'}
        return out

    # ------------------------------------------------------------------ the split
    def player(self, b):
        T, evs = self.T, self.events.get(b, [])
        cells = self.cells(b)
        rk = set(self.rookie(b))
        recs = self.records(b)
        signs = [e for e in evs if e['kind'] in ('sign', 're-sign') and e.get('contract') not in NOT_A_CONTRACT]
        ended_kinds = ('waive', 'release', 'retired')
        ext = ([(d, t, 'extension on record') for d, t in self.ext.get(b, [])] +
                     [(r['date'], self._holder(b, r['date']), 'extension on record') for r in recs.values() if r['kind'] == 'extension' and r['date']])
        ext = [x for x in ext if x[1]]
        out, n = [], len(cells)

        def signing(c, i):
            """The signing that made this salary: by this team, or by one that then traded him here, effective this season."""
            hit = []
            for e in signs:
                if self.effective(e['date']) != c['season']:
                    continue
                if e['to'] == c['team'] or self.path(b, e['to'], c['team'], e['date'], f"{int(c['season'][:4]) + 1}-06-30") is not None:
                    hit.append(e)
            return hit[-1] if hit else None

        def inside(s):
            return max((x for x in recs if x <= s <= nxt(x, recs[x]['years'] - 1)), default=None)

        for i, c in enumerate(cells):
            s, t = c['season'], c['team']
            ev = signing(c, i)
            # the contract he was playing on the season before: same team, or carried here by trades
            pred, hops = None, None
            for con in reversed(out):
                last = con['seasons'][-1]
                if last['season'] != nxt(s, -1) or con.get('closed'):
                    continue
                ps = last['season']
                h = None
                if last['team'] == t:
                    h = []
                else:
                    e1 = f"{int(s[:4]) + 1}-06-30"
                    after = (dt.date.fromisoformat(self.end(ps)) - dt.timedelta(days=45)).isoformat()
                    h = self.path(b, last['team'], t, after, e1)
                    if h is None:
                        h = self.path(b, last['team'], t, self.opener(ps), e1)
                if h is not None:
                    pred, hops = con, h
                    break
            why, kind, e_used = None, None, None
            if pred is None:
                why = 'first' if not out else 'gap or new team'
            else:
                last = pred['seasons'][-1]
                rs = inside(s)
                prs = inside(last['season'])
                waived = [e for e in evs if e['kind'] in ended_kinds and e['from'] in {last['team'], t} | {h['to'] for h in hops}
                          and max(pred['date'] or '0', self.opener(last['season'])) < e['date'] <= self.end(s) and e['date'] > (hops[-1]['date'] if hops and e['from'] == t else '0')]
                waived = [e for e in waived if e['date'] < (ev['date'] if ev else '9999') or not ev]
                claimed = [e for e in evs if e['kind'] == 'claim' and e['to'] == t and waived and waived[-1]['date'] <= e['date']]
                if s in rk and last['season'] in rk and not ev_after_waiver(ev, waived):
                    if ev and ev['date'] > (pred['date'] or '0'):
                        ext.append((ev['date'], ev['to'], 'signed during his rookie deal'))
                elif waived and (ev or claimed):
                    why = 'claimed' if claimed and not ev else 'signing after a waiver'
                elif rs and prs == rs:
                    if ev and ev['date'] > (pred['date'] or '0'):
                        if recs[rs].get('past'):
                            why = 'signing'                            # an option declined: he signed again
                        else:
                            ext.append((ev['date'], ev['to'], 'signed during the contract on record'))
                elif rs == s and recs[s]['kind'] == 'extension':
                    why = 'extension on record'
                elif rs == s:
                    why = 'contract on record'
                elif last['season'] in rk:
                    why = 'end of the rookie-scale term'
                elif pred.get('signed_years') and len(pred['seasons']) >= pred['signed_years']:
                    why = 'end of the signed length'
                elif any(x.get('option_declined') == s and x['signed'] == pred['date'] for x in self.terms.get(b, [])):
                    why = 'option declined'
                else:
                    # a signing after the old contract's last game, or during this season
                    e = ev if ev and ev['date'] > (pred['date'] or '0') else None
                    is_ext = False
                    if e and e['to'] in {last['team'], t}:
                        in_season = self.opener(s) <= e['date'] <= self.end(s)
                        two = any(x['kind'] in ('sign', 're-sign') and x.get('contract') == 'two-way' and self.effective(x['date']) in (s, last['season']) for x in evs)
                        near = any(abs((dt.date.fromisoformat(d) - dt.date.fromisoformat(e['date'])).days) <= 3 for d, _, w in ext if w == 'extension on record')
                        ok = step_ok(last['pay'], c['pay'])
                        jump = s >= RAISES_FROM and self._later_jump(cells, i, signing) and (len(pred['seasons']) < 2 or self._even(pred['seasons'] + [c]))
                        # an extension: on record that day; signed in season while a contract paid him; or a re-signing whose first
                        # season continues the old contract before a step no one contract allows (Kevin Love, CLE, July 24, 2018)
                        is_ext = near and (not ok or ok) and self._ext_later(recs, e, s, jump, ok) \
                            or (e['from'] == e['to'] and ok and bool(jump)) \
                            or (in_season and e['from'] == e['to'] and ok and not two and not waived)
                    if e and is_ext:
                        ext.append((e['date'], e['to'], 'extension (a re-signing while the contract ran)'))
                    elif e:
                        why = 'signing'
                    elif hops and (self._ended(b, hops, last, c, pred, rk) or (
                            max_term(pred) and len(pred['seasons']) == max_term(pred) and self._even(pred['seasons']) and self._summer(hops, s)
                            and not any(x[2] == 'extension on record' and (pred['date'] or '0') < x[0] <= f'{s[:4]}-10-31' for x in ext))):
                        why = 'sign-and-trade'
                    elif self._stepped(b, pred, last, c, rk):
                        why = 'step in pay'
            if why is None:
                pred['seasons'].append(c)
                if hops:
                    pred['trades'] += [h['date'] for h in hops]
                continue
            # a new contract
            if pred is not None:
                pred['closed'], pred['ended'] = True, why
            date, team, k = None, t, None
            if why in ('extension on record', 'contract on record'):
                r = recs[s]
                date, k = r['date'], 'extension' if r['kind'] == 'extension' else 'signing'
                if not date:                                    # no date on the record: GM Savant's own extension record before the season
                    cand = [x for x in ext if (pred['date'] if pred else '0') < x[0] <= f'{s[:4]}-10-31']
                    date = max(x[0] for x in cand) if cand else None
                hold = self._holder(b, date) if date else None
                team = hold or t
                if ev and not (date and ev['date'] < date) and k != 'extension':
                    date, team = ev['date'], ev['to']
            elif ev and why not in ('claimed', 'end of the rookie-scale term', 'step in pay', 'end of the signed length'):
                date, team = ev['date'], ev['to']
                k = 'signing'
            elif ev and why == 'end of the signed length':
                date, team, k = ev['date'], ev['to'], 'signing'
            elif ev and why == 'end of the rookie-scale term' and ev['date'] >= f'{s[:4]}-06-01':
                date, team, k = ev['date'], ev['to'], 'signing'
            elif why == 'claimed':
                cl = [e for e in evs if e['kind'] == 'claim' and e['to'] == t and e['date'] <= self.end(s)][-1]
                date, k = cl['date'], 'claim'
            elif pred is not None:
                # an extension signed while the last contract ran and not used yet; the latest signed before this season
                used = {x['date'] for x in out}
                lo = pred['date'] or '0'
                cand = [x for x in ext if x[0] not in used and lo < x[0] <= f'{s[:4]}-10-31' and x[1] is not None]
                # (the team that signed it: the one holding him that day)
                cand = [x for x in cand if x[1] in self._holders(pred, t)]
                if cand:
                    x = max(cand, key=lambda z: (z[2] == 'extension on record', z[0]))
                    date, team, k = x[0], x[1], 'extension'
                elif why == 'sign-and-trade':
                    h = next((h for h in hops if f'{s[:4]}-07-01' <= h['date'] < self.opener(s)), hops[-1])
                    date, team, k = h['date'], h['from'], 'signing'
            if k is None and not ev:
                short = [e for e in evs if e['kind'] in ('sign', 're-sign', 'claim') and e['to'] == t and self.effective(e['date']) == s]
                if short:
                    e_ = short[-1]
                    date, k = e_['date'], 'claim' if e_['kind'] == 'claim' else e_.get('contract')
            if k is None:
                date, k = f'{s[:4]}-07-01', 'inferred'
            date = date or f"{s[:4]}-07-01"
            con = {'br_id': b, 'team': team, 'date': date, 'kind': k, 'start': s, 'seasons': [c], 'trades': [], 'why_new': why, 'end_unknown': None, 'start_unknown': True if why == 'past the maximum term' else None,
                   'ledger_contract': ev.get('contract') if ev and date == ev['date'] else None, 'ledger_kind': ev['kind'] if ev and date == ev['date'] else None,
                   'rights': ev.get('rights') if ev and date == ev['date'] else None, 'source': ev.get('source') if ev and date == ev['date'] else None}
            if s in rk and s == min(rk):
                con['kind'] = 'rookie scale'
            elif not out and ev and ev.get('rights') == 'draft rights':
                con['kind'] = 'draft rights'
            self._length(b, con, recs)
            out.append(con)
        self._cut_at_next_signing(b, out)
        out = self._second_pass(b, [c for c in out if c['seasons']], ext)
        self._finish(b, out, evs)
        return out

    def _cut_at_next_signing(self, b, out):
        """A player's next contract, with any team, ends this one: seasons the old team's list still shows after it are dead
        money with no waiver on file (an amnesty or a buyout: Josh Childress, PHX, 2012; Drew Gooden, MIL, 2013)."""
        for i, c in enumerate(out):
            for n in out[i + 1:]:
                if not c['seasons'] or not n['seasons']:
                    continue
                before = n['date'] and n['date'] < self.opener(n['start']) and n['kind'] in ('signing', 'extension')
                cut = [x for x in c['seasons'] if x['season'] > n['start'] or (x['season'] == n['start'] and before and x['team'] != n['seasons'][0]['team'])]
                if cut and n['seasons'][0]['team'] != c['seasons'][-1]['team']:
                    c['seasons'] = [x for x in c['seasons'] if x not in cut]
                    c['ended'], c['closed'] = 'signed elsewhere; the rest is dead money', True
                    c['cut_dead'] = [(x['season'], x['team'], x['pay']) for x in cut]
                    self.dead_unmarked[b] |= {(x['season'], x['team'], x['pay'], n['date']) for x in cut}
                    self.cut |= {(b, x['season'], x['team']) for x in cut}

    def _second_pass(self, b, out, ext):
        """Where a contract hides the one after it: an extension on record that no step, record or signing placed starts where
        the raises change (a contract's raises are one amount a season: LeBron James 2018 to 2024 reads +1.8, +1.8, +2.0, +3.3,
        +3.1 million), if one split alone explains the pay; and a run longer than the longest contract allowed is cut there,
        both ends marked not known."""
        # a contract renegotiated and extended the same day is one signing (Domantas Sabonis, SAC, July 6, 2023: 2023-24 raised,
        # then four seasons)
        merged = []
        for c in out:
            p = merged[-1] if merged else None
            if p and p['date'] == c['date'] and p['team'] == c['team'] and p['kind'] == c['kind'] == 'extension' and c['start'] == nxt(p['seasons'][-1]['season']):
                p['seasons'] += c['seasons']
                p['trades'] += c['trades']
                p['ended'], p['closed'] = c.get('ended'), c.get('closed')
                for k in ('signed_years', 'total_reported', 'length_source'):
                    p.pop(k, None)
                p['renegotiated'] = True
                continue
            merged.append(c)
        out = merged
        res = []
        used = {c['date'] for c in out}
        todo = list(out)
        while todo:
            c = todo.pop(0)
            ss = c['seasons']
            x = next((x for x in sorted(ext) if x[0] not in used and (c['date'] or '0') < x[0]
                      and x[1] in {y['team'] for y in ss} and self.effective(x[0]) <= ss[-1]['season'] and c['kind'] != 'rookie scale'), None)
            k = None
            if x and not c.get('signed_years'):
                e = self.effective(x[0])
                lo = nxt(e) if self.opener(e) <= x[0] <= self.end(e) else e
                inc = [z['pay'] - a['pay'] for a, z in zip(ss, ss[1:])]
                fits = [i for i in range(1, len(ss)) if ss[i]['season'] >= lo and self._even(ss[:i]) and self._even(ss[i:])
                        and (i < 2 or abs(inc[i - 1] - inc[i - 2]) > 0.01 * ss[0]['pay'])]
                if not self._even(ss) and len(fits) == 1:
                    k, why, date, team = fits[0], 'extension, its start read from the raises', x[0], x[1]
            if k is None and max_term(c) and len(ss) > max_term(c) and not c.get('signed_years'):
                k, why, date, team = max_term(c), 'past the maximum term', f"{ss[max_term(c)]['season'][:4]}-07-01", ss[max_term(c)]['team']
                c['end_unknown'] = True
            if k is None:
                res.append(c)
                continue
            new = {**c, 'kind': 'extension' if 'raises' in why else 'inferred', 'seasons': ss[k:], 'start': ss[k]['season'], 'date': date, 'team': team,
                   'why_new': why, 'ledger_contract': None, 'ledger_kind': None, 'rights': None, 'start_unknown': True if 'past' in why else None, 'end_unknown': None}
            c['seasons'], c['ended'] = ss[:k], why
            used.add(date)
            res.append(c)
            todo.insert(0, new)
        return res

    def _even(self, ss):
        """Pay one contract could pay: the same raise (or cut) each season, within 1% of the first salary."""
        p = [x['pay'] for x in ss]
        d = [z - a for a, z in zip(p, p[1:])]
        return all(abs(x - d[0]) <= 0.01 * p[0] for x in d)

    def _ext_later(self, recs, e, s, jump, ok):
        """An extension on record dated with this signing whose terms start after season s: the old contract still pays s."""
        for st, r in recs.items():
            if r['date'] and abs((dt.date.fromisoformat(r['date']) - dt.date.fromisoformat(e['date'])).days) <= 3:
                return st > s
        return bool(ok)

    def _holders(self, pred, t):
        return {x['team'] for x in pred['seasons']} | {t, pred['team']}

    def _holder(self, b, date):
        """The team holding him on a date, from the ledger."""
        cur = None
        for e in self.events.get(b, []):
            if e['date'] > date:
                break
            if e['kind'] not in ('repair',):
                cur = e['to']
        return cur if cur not in ('POOL', 'DRAFT', 'RETIRED') else None

    def _length(self, b, con, recs):
        """The length as signed, where a record has it."""
        r = recs.get(con['start'])
        if r:
            con.update(signed_years=r['years'], total_reported=r['total'], length_source=r['source'])
            return
        d = lambda x: abs((dt.date.fromisoformat(x) - dt.date.fromisoformat(con['date'])).days)
        for x in self.terms.get(b, []):
            if d(x['signed']) <= 3:
                con.update(signed_years=x['years'], total_reported=x.get('total'), length_source=x['sources'][0], option_declined=x.get('option_declined'))
                return
        if con['kind'] in ('signing', 'extension', 'draft rights'):
            for day, y in self.espn.get(b, []):
                if d(day) <= 6:
                    con.update(signed_years=y, length_source="ESPN's transactions")
                    return

    def _later_jump(self, cells, i, signing):
        """A later season of the run steps beyond one contract's limits with no signing of its own: the contract after c."""
        for j in range(i + 1, min(i + 4, len(cells))):
            a, z = cells[j - 1], cells[j]
            if z['season'] != nxt(a['season']) or z['team'] != a['team'] or signing(z, j):
                return False
            if not step_ok(a['pay'], z['pay']):
                return z['pay'] > SMALL * (cap(z['season']) or 1e12)
        return False

    def _summer(self, hops, s):
        return any(f'{s[:4]}-07-01' <= h['date'] < self.opener(s) for h in hops)

    def _ended(self, b, hops, last, c, pred, rk):
        """A trade between seasons that was a sign-and-trade (his contract had ended): a recorded one, or a first salary with
        the new team one contract would not have paid (a step, or falling where it had been rising), from 1999-00."""
        for h in hops:
            d, fa = h['date'], f"{c['season'][:4]}-07-01"
            if d < fa or d >= self.opener(c['season']):
                continue
            if any(abs((dt.date.fromisoformat(z) - dt.date.fromisoformat(d)).days) <= 3 for z in self.snt.get(b, [])):
                return True
            if c['season'] in rk or last['season'] < RAISES_FROM:
                return False
            if self._stepped(b, pred, last, c, rk):
                return True
            ps = pred['seasons']
            if len(ps) >= 3 and self._even(ps) and not self._even(ps + [c]) and abs((c['pay'] - last['pay']) - (last['pay'] - ps[-2]['pay'])) > 0.02 * ps[0]['pay']:
                return True                     # the same raise every season until the trade, then another (Amar'e Stoudemire, July 2010)
            p2 = pred['seasons'][-2]['pay'] if len(pred['seasons']) > 1 else None
            if c['pay'] < last['pay'] and not (p2 and last['pay'] < p2) and c['pay'] > SMALL * (cap(c['season']) or 1e12):
                return True
        return False

    def _stepped(self, b, pred, last, c, rk):
        if last['season'] < RAISES_FROM or c['season'] in rk:
            return False
        v0, v1 = last['pay'], c['pay']
        k0, k1 = cap(last['season']), cap(c['season'])
        if k0 and k1 and v0 < SMALL * k0 and v1 < SMALL * k1:
            return False
        if len(pred['seasons']) == 1 and pred['date'] and self.opener(last['season']) < pred['date'] <= self.end(last['season']):
            a, z, d = (dt.date.fromisoformat(x) for x in (self.opener(last['season']), self.end(last['season']), pred['date']))
            v0 = v0 / max(((z - d).days + 1) / ((z - a).days + 1), 0.05)      # a first season signed after opening night, on a full-season footing
        return not step_ok(v0, v1)

    def _finish(self, b, out, evs):
        T = self.T
        dead = defaultdict(list)
        for r in T.HIST_BY.get(b, []):
            dm = (r.get('detail') or {}).get('dead_money')
            if dm and r['cap_hit']:
                dead[r['team']].append((r['season'], dm.get('waived'), r['cap_hit']))
        for c in self.cur.get(b, []):
            for x in c['seasons']:
                if x['dead_money'] and x['cap_hit'] and x['season'] >= T.SEASON:
                    dead[c['team']].append((x['season'], None, x['cap_hit']))
        for i, c in enumerate(out):
            z = c['seasons'][-1]
            if not c.get('ended') and i + 1 < len(out):
                c['ended'] = 'not continued: ' + out[i + 1]['why_new']
            w = [e for e in evs if e['kind'] in ('waive', 'release', 'retired') and e['from'] == z['team']
                 and max(c['date'] or '0', self.opener(z['season'])) <= e['date'] <= (out[i + 1]['date'] if i + 1 < len(out) and out[i + 1]['date'] else f"{int(z['season'][:4]) + 1}-10-31")]
            if w:
                c['ended'], c['waived_on'] = 'waived' if w[0]['kind'] != 'retired' else 'retired', w[0]['date']
                dm = [x for x in dead.get(z['team'], []) if x[0] > z['season'] and (x[1] is None or x[1] == w[0]['date'])]
                c['dead_money_after'] = {'team': z['team'], 'seasons': sorted(x[0] for x in dm), 'total': sum(x[2] for x in dm),
                                         'by_season': sorted([x[0], x[2]] for x in dm)} if dm else None
            if z['season'] >= T.SEASON:
                c['running'] = True
                c['ended'] = None
            if c.get('signed_years') and len(c['seasons']) > c['signed_years']:
                c['longer_than_signed'] = True


def ev_after_waiver(ev, waived):
    return bool(ev and waived and waived[-1]['date'] <= ev['date'])


_B, _ALL = None, None


def build(T=None):
    """Every contract since 1984-85: [{br_id, team (that signed it), date, kind, start, seasons: [{season, team, pay, row}],
    signed_years, total_reported, ended, ...}], each player's in order."""
    global _B, _ALL
    if _ALL is None:
        if T is None:
            with contextlib.redirect_stdout(io.StringIO()):
                import build_tab as T
        _B = Builder(T)
        _ALL = {}
        for b in sorted(set(T.HIST_BY) | set(_B.cur)):
            cs = _B.player(b)
            if cs:
                _ALL[b] = cs
    return _ALL


def contract_at(b, season, team=None):
    """The contract a season's salary belongs to (team: the one paying it), or None."""
    for c in build().get(b, []):
        for x in c['seasons']:
            if x['season'] == season and (team is None or x['team'] == team):
                return c
    return None


def check(all_):
    """The invariants: a row in one contract only; consecutive seasons; totals on file equal the seasons' sum."""
    out = {'twice': [], 'gaps': [], 'totals_off': [], 'totals_ok': 0, 'totals_partial': [], 'too_long': []}
    seen = {}
    for b, cs in all_.items():
        for c in cs:
            ss = [x['season'] for x in c['seasons']]
            for x in c['seasons']:
                k = (b, x['season'], x['team'])
                if k in seen:
                    out['twice'].append(k)
                seen[k] = 1
            if any(nxt(a) != z for a, z in zip(ss, ss[1:])):
                out['gaps'].append((b, ss))
            if c.get('total_reported') and c.get('signed_years'):
                tot = sum(x['pay'] for x in c['seasons'])
                if len(ss) < c['signed_years']:
                    out['totals_partial'].append((b, c['start'], len(ss), c['signed_years'], c.get('option_declined') or c.get('ended')))
                elif abs(tot - c['total_reported']) <= max(1_000_000, 0.015 * c['total_reported']):
                    out['totals_ok'] += 1
                else:
                    out['totals_off'].append((b, c['team'], c['date'], ss[0], ss[-1], tot, c['total_reported']))
            if c.get('longer_than_signed'):
                out['too_long'].append((b, c['date'], len(ss), c['signed_years'], c.get('length_source')))
    return out


def public(c):
    return {'br_id': c['br_id'], 'team': c['team'], 'date': c['date'], 'kind': c['kind'], 'start': c['start'],
            'seasons': [[x['season'], x['team'], x['pay'], x.get('option')] for x in c['seasons']], 'total': sum(x['pay'] for x in c['seasons']),
            **{k: c[k] for k in ('signed_years', 'total_reported', 'length_source', 'option_declined', 'ended', 'waived_on', 'dead_money_after', 'running', 'end_unknown', 'start_unknown',
                                 'why_new', 'ledger_contract', 'ledger_kind', 'rights') if c.get(k)}}


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    A = build(T)
    os.makedirs(OUT, exist_ok=True)
    rows = [public(c) for b in A for c in A[b]]
    with gzip.GzipFile(FILE, 'wb', mtime=0) as z:
        z.write(json.dumps({'note': __doc__.split('A player')[1].strip() and ('A player' + __doc__.split('A player')[1]).strip(), 'contracts': rows}).encode())
    k = check(A)
    print(f'{len(rows)} contracts, {len(A)} players, kinds', dict(Counter(r['kind'] for r in rows)))
    print('why new:', dict(Counter(r.get('why_new') for r in rows).most_common()))
    print('rows in two contracts:', len(k['twice']), '| gaps inside a contract:', len(k['gaps']), '| totals that add up:', k['totals_ok'],
          '| ended before their length:', len(k['totals_partial']), '| totals off:', len(k['totals_off']), '| longer than signed:', len(k['too_long']))
    for x in k['totals_off'][:40]:
        print('  total off', x)
    for x in k['too_long'][:20]:
        print('  long', x)
    for x in k['totals_partial'][:20]:
        print('  partial', x)


if __name__ == '__main__':
    main()
