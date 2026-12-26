"""beyondpay.py: what a move brought beyond what its players were paid (Adam, Dec 24, 2026: "trading away Trae Young for the hawks? His
contract is one of the worst now").

The conserved streams (grade.py) count what a player gives, whatever he costs. A GM's best and worst moves, and the What if tab, count
this instead: a season's points less the points a salary like his buys, on the Value tab's price of a player (pay_buys.py). Giving up an overpaid man then costs
nothing, and keeping a good man on a fair deal is worth what he gives beyond that deal.

  what a team gets      every season until he leaves, each at what he was paid that season, new deals with the team included; a man waived goes on
                        costing what he is still owed (Damian Lillard, $22 million a season in Milwaukee through 2029-30)
  what a team gives up  the contract he had when he left, and after it each season by the chance, that day, that his old team would still
                        have had him (contract_length.py), and only as far as those seasons were worth more than their pay: it was
                        free not to offer them. Nothing for a man no team signed for the season after he left, or who signed for the minimum:
                        every team passed (Garrison Mathews, whom any of thirty could have had)
  a season to come      only while he is under contract; after that he must be paid again by whoever wants him
  a pick, draft rights  the four rookie-scale seasons at the slot's pay; after them the next deal is at the market
  before 2005-06        his points as they are (a pick's still for four seasons): salaries are in the grades from that season. A man given up, past the contract he left on, counts at
                        the share of a player's points that has gone beyond his new pay since (BEYOND): keeping him was never free

For titles (title=True) a played season counts at the minutes he played in that year's playoff run (playoff_share.py), only for a man who was
there at its end. What a team got counts whole: his pay is charged once, in the points. What it gave up counts only as far as he gave more than his
pay, because that money went to someone else (Boston sent out Jrue Holiday on more than $32 million a season, and Miami, without Lamar Odom, had the room
for LeBron James and Chris Bosh in 2010), and not at all in a season his old team won the title: giving him up did not cost it that one. A pick or
draft rights count what the seasons are worth, pay aside too.
"""
import collections, functools

import grade as GR
import playoff_share as PS
import trade_pay as TP

FROM = 2006
BEYOND = 0.25          # of what a regular who left gave past the contract he left on, the share beyond his new pay, 2005-06 on (tests_whatif.py measures it)
MINIMUM = 0.025        # of the cap: what a minimum deal comes to. A man let go who signed for that was there for every team, and none paid more
RETAIN = ('re-signing', 'extension')


@functools.lru_cache(None)
def pays(aid, y, team):
    """The points his pay for a season buys, None with no salary on file."""
    p = TP.pay_share(aid[7:], y, team)
    return None if p is None else TP.bought(y, p)


def run(aid, y):
    """His minutes in that year's playoff run over his regular season's, 1 where they are not on file."""
    r = PS.share(GR.vid_of(aid), y)
    return 1.0 if r is None else r


def slot(seasons, Y, ov, title=False):
    """A pick's or draft rights' seasons by its slot, less the slot's pay; nothing after the rookie deal."""
    if Y + 1 < FROM:
        return {y: v for y, v in dict(seasons).items() if y <= Y + 4}
    c = TP.pick_costs(Y + 1, ov, 1 if ov <= 30 else 2) or {}
    return {y: v if title and y < GR.NOW_SEASON else v - c[y] for y, v in seasons if y in c}


def owed(aid, pos, seasons, team, first=0, title=False):
    """A player's seasons on a hold that begins at EV[aid][pos], each less his pay for the part of it he was held."""
    day = GR.EV[aid][pos][0]
    y0, end = GR.season_of(day), GR.hold_ends(aid, pos)
    gone = GR.EV[aid][end][0] if end is not None else None
    yg, out, S = GR.season_of(gone) if gone else 9999, {}, dict(seasons)
    paid = {y for b, y in TP.SALARY if b == aid[7:]} if aid[7:] not in _PAID else _PAID[aid[7:]]
    _PAID[aid[7:]] = paid
    for y in sorted(set(S) | {y for y in paid if y0 <= y <= yg}):
        v = S.get(y, 0.0)
        a = TP.left_of(y, day) if y == y0 else 1.0
        b = TP.left_of(y, gone) if y == yg else 0.0
        part = max(0.0, a - b)
        if title and y < GR.NOW_SEASON:
            if b > 0 or part <= 0:
                continue                                    # not there for the playoffs
            whole = GR.VAL.get((GR.vid_of(aid), y), 0.0)
            if whole and y >= first:
                out[y] = whole * run(aid, y)
            continue
        if y < max(FROM, first):
            if y >= first:
                out[y] = v
            continue
        c = pays(aid, y, team)
        if c is None:
            if y < GR.NOW_SEASON:
                out[y] = v
            continue
        x = v - c * part
        if x:
            out[y] = x
    if end is not None and GR.EV[aid][end][2]['kind'] in ('waive', 'release'):
        for y, c in waived(aid, end).items():
            if y >= first and not (title and y < GR.NOW_SEASON):
                out[y] = out.get(y, 0.0) - c
    return out


def waived(aid, end):
    """The points the money still owed to a man let go at EV[aid][end] would have bought, by season: until it is paid out or he comes back."""
    day, team = GR.EV[aid][end][0], GR.EV[aid][end][2]['from']
    y0, back = GR.season_of(day), next((GR.season_of(d) for d, _, e in GR.EV[aid][end + 1:] if e['to'] == team), 9999)
    out = {}
    for y in range(max(FROM, y0), y0 + 15):
        c = TP.owed_after(aid[7:], y, team) if y < back else 0
        if c:
            out[y] = TP.bought(y, c) * (TP.left_of(y, day) if y == y0 else 1.0)
    return out


_PAID = {}


def won(team, y):
    import titlecurve as TC
    return y <= TC.LAST_PLAYED and bool((TC.realized(team, y) or {}).get('won'))


def traded_on(aid, pos, team):
    """The first event after EV[aid][pos] that takes him off this team, where it is a trade it made."""
    ev, end = GR.EV[aid], GR.hold_ends(aid, pos)
    for k in range(pos + 1, len(ev) if end is None else end):
        e = ev[k][2]
        if e['from'] == team and e['to'] != team:
            return k if e['kind'] in ('trade', 'sale') and not GR.signed_and_traded(aid, k) else None
    return None


def until_traded(aid, pos, team, s, title=False):
    """A hold's seasons s with a player the team traded on counted, from that day, at what giving him up cost it (lost): the same number the trade is
    charged, so the two cancel when both stand."""
    k = traded_on(aid, pos, team)
    return s if k is None else add([(1, s), (-1, full(aid, k, title)), (1, lost(aid, k, team, title=title))])


def got(aid, pos, title=False):
    """What getting him at EV[aid][pos] brought the team that did."""
    s = full(aid, pos, title)
    if pos is None or not aid.startswith('player:') or GR.in_rights(aid, pos):
        return s
    return until_traded(aid, pos, GR.EV[aid][pos][2]['to'], s, title)


def full(aid, pos, title=False):
    """What the hold that begins at EV[aid][pos] brought, less its pay, whoever had it after a trade."""
    if pos is None:
        return {}
    if not aid.startswith('player:'):
        a = GR.A[aid]
        s = GR.held(aid, pos)
        if not s or not a.get('year') or not aid.startswith('pick:'):
            return dict(s)
        ov = a.get('overall') or TP.slot_like(dict(s), GR.TODAY)
        return slot(s, a['year'], ov, title)
    rw = GR.in_rights(aid, pos)
    if rw:
        return slot(GR.held(aid, pos), rw[0], rw[1], title)
    to = next((e['to'] for _, _, e in GR.EV[aid][pos:] if e['to'] not in GR.NON_TEAM), None)        # let go: the team that signed him next, not
    return owed(aid, pos, GR.held(aid, pos), to, title=title)                                      # the one still paying him


def lost(aid, pos, frm, free=False, title=False):
    """What giving him up at EV[aid][pos] cost: what his next team got, less its pay; past the contract he left on (all of it, for a man
    who left as a free agent) not less than nothing."""
    if not aid.startswith('player:') or pos is None or GR.in_rights(aid, pos):
        return full(aid, pos, title)
    s = full(aid, pos)
    day = GR.EV[aid][pos][0]
    y0 = GR.season_of(day)
    if free and not GR.SN.in_season(day):                       # a deal that ran out on June 30: the first season without him is the next
        y0 = max(y0, GR.season_of(f'{day[:4]}-07-01'))
    L = 0 if free else TP.contract(aid, frm, day) or 0
    nxt = GR.EV[aid][pos + 1][2]['to'] if free and pos + 1 < len(GR.EV[aid]) else None
    if nxt == frm:                                              # let go and signed again: he never left (George Hill, 2019)
        return {}
    if free:
        back = next((d for d, _, e in GR.EV[aid][pos + 1:] if e['to'] not in GR.NON_TEAM), None)
        if back is None or GR.season_of(back) > y0 + (1 if GR.SN.in_season(day) else 0):
            return {}
        paid = TP.pay_share(aid[7:], max(y0, GR.season_of(back)), nxt)
        if paid is not None and paid <= MINIMUM and y0 >= FROM:
            return {}
    kept = GR._cm().on_the_day(aid, frm, day)
    y1 = min((y for y in s if y >= y0), default=y0)
    stay = lambda y: 1.0 if y < y0 + L else min(1.0, kept.get(y, 0.0) / (kept.get(y1) or 1.0)) if free else kept.get(y, 0.0)
    s = {y: v * BEYOND if y0 + L <= y < FROM else v for y, v in s.items()}
    if sum(v * stay(y) * GR.w(y, y0) for y, v in s.items() if y >= y0 + L) < 0:
        s = {y: v for y, v in s.items() if y < y0 + L}
    if title:                                                   # what he gave beyond his pay, and no title comes from the money itself:
        s = {y: max(0.0, v) * (run(aid, y) if y < GR.NOW_SEASON else 1.0)      # whoever it brought counts in his own move. A title his old
             for y, v in s.items() if not won(frm, y)}                          # team won without him, giving him up did not cost it
    return {y: v * stay(y) for y, v in s.items()}


def add(parts):
    out = collections.Counter()
    for sg, s in parts:
        for y, v in s.items():
            out[y] += sg * v
    return dict(out)


def stream(d, title=False):
    """A decision's seasons beyond pay, or None where it has none of its own (a first contract that goes with the pick)."""
    t, team = d['type'], d['team']
    if t in ('trade', 'sign-and-trade'):
        ins, outs, parts = set(d['in']), set(d['out']), []
        for e in GR.BYTX.get(d['tx'], []):
            if e['kind'] not in ('trade', 'sale'):
                continue
            a = e['asset']
            at = GR.pos_of(a, d['tx'], e['kind'], e['from'], e['to'], e['date'])
            if e['to'] == team and a in ins and a not in outs:
                parts.append((1, got(a, at, title)))
            elif e['from'] == team and a in outs and a not in ins and at is not None and not (a.startswith('player:') and GR.signed_and_traded(a, at)):
                parts.append((-1, lost(a, at, team, title=title)))
        return add(parts)
    if t == 'draft':
        aid, Y = f"player:{d['player_br']}", int(d['date'][:4])
        ev = GR.EV.get(aid, [])
        pos = next((k for k, x in enumerate(ev) if x[2]['kind'] == 'drafted' and x[0] == d['date']), None)
        sl = slot(GR.slot_held(Y, d['slot'], d['date']), Y, d['slot'], title)
        if pos is None:
            return add([(-1, sl)])
        return add([(1, until_traded(aid, pos, team, owed(aid, pos, GR.kept_held(aid, pos), team, first=Y + 1, title=title), title)), (-1, sl)])
    aid, day = d['asset'], d['agreed']
    ev = GR.EV.get(aid, [])
    if t == 'extension':
        pos = max((k for k, x in enumerate(ev) if x[0] <= day), default=None)
        if pos is None:
            return None
        y1 = GR.extension_starts(aid, team, day)[0]
        s = until_traded(aid, pos, team, owed(aid, pos, GR.kept_held(aid, pos), team, first=y1, title=title), title)
        return {y: v for y, v in s.items() if y >= y1}
    if t in ('signing', 'waiver claim', 're-signing'):
        pos = next((k for k, x in enumerate(ev) if x[0] == d['date'] and x[2]['to'] == team), None)
        if pos is None and t == 're-signing':
            pos = max((k for k, x in enumerate(ev) if x[0] <= day), default=None)
        if pos is None:
            return None
        return until_traded(aid, pos, team, owed(aid, pos, GR.kept_held(aid, pos), team, title=title), title) if t == 're-signing' else got(aid, pos, title)
    pos = next((k for k, x in enumerate(ev) if x[0] == d['date'] and x[2]['from'] == team), None)          # let go
    return None if pos is None else add([(-1, lost(aid, pos, team, free=True, title=title))])


DECIDED = {'trade', 'sale', 'sign', 'claim', 're-sign', 'waive', 'release', 'lapsed (inferred)'}        # conserve.booked: the rest is no one's move


def undecided(d, title=False):
    """What a move's stream counts for a player after he left by a move no one decided (an expansion draft, a repair in the
    ledger): the books take it off the team under no GM's name, so taking the move out must not take it off again."""
    ins = [f"player:{d['player_br']}"] if d['type'] == 'draft' else d['in'] if d['type'] in ('trade', 'sign-and-trade') else [d['asset']]
    parts = []
    for a in ins:
        if a.startswith('player:'):
            k = next((k for k, (_, _, e) in enumerate(GR.EV.get(a, [])) if e['date'] >= d['date'] and e['from'] == d['team'] and e['to'] != d['team'] and e['kind'] != 'drafted'), None)
            if k is not None and GR.EV[a][k][2]['kind'] not in DECIDED:
                parts.append((1, full(a, k, title)))
    return add(parts)


def _event(a, d):
    e = next((e for e in GR.BYTX.get(d['tx'], []) if e['asset'] == a and e['kind'] in ('trade', 'sale') and e['from'] == d['team']), None)
    return e, e and GR.pos_of(a, d['tx'], e['kind'], e['from'], e['to'], e['date'])


def then(a, d):
    """What a man or a pick sent in this trade was worth that day beyond his pay, by season: the contract he was on, as trade_pay.py has it.
    For titles nothing: a title counts for the men who were there, so what he was traded for is the later trade's (Eric Bledsoe was sent to New
    Orleans for Jrue Holiday before Milwaukee won in 2021, and that title is not the Bledsoe trade's)."""
    whole = GR.expected(a, d['team'], d['agreed'])[0]
    if d['agreed'] >= '2005-07-01':
        e, _ = _event(a, d)
        s = (TP.player(a, e['from'], d['agreed'], e, d['tx']) if a.startswith('player:') else TP.pick(a, d['agreed']) if a.startswith('pick:') else (None,))[0]
        if s is not None:
            return s, {}
    return whole, {}


def sent_on(a, d):
    """What the move that brought him counts from this trade on: what giving him up cost, for titles too."""
    _, at = _event(a, d)
    return lost(a, at, d['team']), lost(a, at, d['team'], title=True)
