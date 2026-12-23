"""
pick_owner.py — whose pick was it? The original team of every traded first- and second-round pick (B474).

Until Dec 23, 2026 a pick's original team reached the at-the-time price only where a trade note spelled it out ("LAC own"),
which our sources do from about 2020. Every other traded pick, 447 of 575 first-rounders, was priced as the average pick of
its round: the Clippers' 2011 first (it became Kyrie Irving) like the Lakers' 2011 first (No. 27).

Two sources name the team, and a third checks them:
  page     Wikipedia's draft page: "Cleveland Cavaliers (from L.A. Clippers)". When it lists no other team, the team that
           picked, a weaker word: the pages of the 1980s and 1990s leave out many second-round trades
  record   the first team to trade the pick in our ledger
  table    the final standings: the team's place in that season has to fit the slot, lottery moves and ties allowed

Page and record agree: that team. One of them only: that team, if the table does not rule it out. They differ: the one the
table fits; if it fits both, the page where it names a team (our record can miss a pick's first trade), else the record.
Otherwise nobody, and the pick keeps the average slot, listed in out/pick_owner.json.

This is not hindsight: both sides knew whose pick they were trading. What they did not know, the slot, stays a forecast
from that team's record on the day (lottery.py). The exception is a pick that could have come from more than one team
("the better of"), priced as the one it turned out to be; those are few and the trade's own terms are kept where known.

    python3 pick_owner.py      # -> out/pick_owner.json  {asset: {team, by, page, record, fits}}
"""
import collections, json, os

import lottery

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
SLACK = 3        # forfeited and expansion picks, and playoff teams with worse records, move a slot a little


def standings(R, y):
    """{team: (best, worst) place counted from the league's worst record}, ties sharing a range."""
    w = {f: lottery.record(g) for f, g in R.get(y, {}).items()}
    p = {f: a / n for f, (a, n) in w.items() if n >= 40}
    return {f: (1 + sum(v < p[f] for v in p.values()), sum(v <= p[f] for v in p.values())) for f in p}


def fits(place, teams, y, rnd, overall, first_round):
    """Could the team in this place have held this slot? None when there is no table for the year."""
    if not place:
        return None
    lo, hi = place
    slot = overall - (first_round if rnd == 2 else 0)
    if lo - SLACK <= slot <= hi + SLACK:
        return True
    lottery_teams = max(0, teams - 16)
    if rnd == 1 and y >= 1985 and lo <= lottery_teams + SLACK:
        drawn = lottery_teams if y <= 1986 else 4 if y >= 2019 else 3
        return slot <= drawn or lo <= slot <= hi + drawn + SLACK
    return False


def decide(page, named, record, fit):
    """(team, how). named: the page says "(from ...)", not just who picked. fit: {team: True / False / None}"""
    if page and page == record:
        return (page, 'page and record') if fit.get(page) is not False else (None, 'page and record, table differs')
    c = [t for t in (page, record) if t]
    if len(c) == 1:
        return (c[0], 'page only' if page else 'record only') if fit.get(c[0]) is not False else (None, 'one source, table differs')
    ok = [t for t in c if fit.get(t) is not False]
    if len(ok) == 1:
        return ok[0], ('page' if ok[0] == page else 'record') + ', the table rules out the other'
    if len(ok) == 2:
        return (page, 'page names it, record differs') if named else (record, 'record, page lists no other team')
    return None, 'no source, or the table rules out both'


def build(assets, events, drafts, R):
    first, got = {}, collections.defaultdict(set)
    for e in events:
        if e['asset'].startswith('pick:') and e['kind'] == 'trade' and e.get('from'):
            first.setdefault(e['asset'], e['from'])
            got[e['asset']].add(e['to'])
    tables, out = {}, {}
    for aid, record in first.items():
        a = assets.get(aid, {})
        y, rnd, ov = a.get('year'), a.get('round'), a.get('overall')
        if rnd not in (1, 2) or not y:
            continue
        if not ov:
            continue                    # not yet used: the ledger names the owner (every such trade is from 2017 on)
        if y not in tables:
            tables[y] = standings(R, y)
        T = tables[y]
        pk = (drafts.get(str(y)) or {}).get('picks', {})
        row = pk.get(str(ov))
        page = (row['from'] or row['team']) if row else None
        if page != record and row and row['from'] in got[aid]:
            page = None                 # the page names the last team to hold it, not the first (1990 No. 2, Gary Payton: Seattle's own, back from Golden State)
        n1 = sum(1 for v in pk.values() if v['round'] == 1) or len(T)
        fit = {t: fits(T.get(t), len(T), y, rnd, ov, n1) for t in {page, record} if t}
        team, by = decide(page, bool(page and row['from']), record, fit)
        out[aid] = {'team': team, 'by': by, 'page': page, 'record': record, 'fits': fit.get(team) if team else fit}
    return out


def load():
    p = os.path.join(OUT, 'pick_owner.json')
    return json.load(open(p)) if os.path.exists(p) else {}


if __name__ == '__main__':
    L = lambda f: json.load(open(os.path.join(OUT, f)))
    out = build(L('ledger_assets.json'), L('ledger_events.json'), L('wiki_drafts.json'), lottery.results())
    json.dump(out, open(os.path.join(OUT, 'pick_owner.json'), 'w'), indent=0)
    for rnd in (1, 2):
        c = collections.Counter(v['by'] for k, v in out.items() if k.split(':')[2] == str(rnd))
        print(f'round {rnd}:', dict(c.most_common()))
