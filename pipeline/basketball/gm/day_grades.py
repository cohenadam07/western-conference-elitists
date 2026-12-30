"""
day_grades.py — every move as our models had it on the day it was made, and nothing that came after (Adam, Dec 29, 2026:
"at the time meaning given what our models project at the time, not how much value has been accumulated at the time he was
there"). GMs are ranked by the sum of these under "At the time": no games won, no roster he was handed, no result.

One number a move, in points (31.7 a win) and titles, each against what an average GM does with the same kind of move:
  a trade          what came in less what went out, each player and pick by what he was projected to give over the seasons he was
                   under contract, less what his pay buys (trade_pay.py). Both sides add up to zero. A man on a contract with no
                   figure on file, or signed only to be sent on, counts as fairly paid. Before July 2005 there is no pay to take
                   off: the players and picks alone, times SHRINK, what a side that far ahead on players was ahead after pay in
                   the trades since (a team gets the better players mostly by paying them more).
  a deal           a signing, re-signing or extension: what the market would have paid for his projection, less his pay
                   (contract_grades.py), less the average deal of its kind. No pay on file, no grade: counted as a fair deal.
  a draft pick     2008 and from 2010: the man taken against the best one left on that year's boards, as grade.py has it, less
                   the average pick in that range. Before, with no boards on file, by Adam's rule (Dec 29, 2026): "just go based on
                   the pick slot there and who they left on the board. The later after your pick a player who turned out really
                   good goes, the less it should hurt you (because more teams passed and thus it was less obvious)". The best man
                   taken after him, by ten seasons, less the man taken: worth a 1/FADE part less with every team that also passed;
                   against the average miss in that range; scaled so those drafts move a GM as much as the ones with boards.
                   This is the one place a result counts, because it is the only trace of who was well thought of that year.
                   FADE is not a guess: where there are boards, a man who turned out better was ranked above the one taken 45% of
                   the time when he went next, a third of the time five picks later, 1 in 10 twenty picks later.
Titles: the same seasons through the title curve as of that day (titlecurve.with_without). The curve is fitted on earlier
seasons only, except before about 2000, where there are too few and the first one that could be fitted stands in.
Waivers, men let go in free agency and coaches are not in it.

    python3 day_grades.py      # after trade_pay.py -> out/day_grades.json {meta, grades: {decision id: [points, titles, basis]}}
"""
import collections, json, math, os

import grade as GR
import salary_slots as SAL
import titlecurve as TC
import trade_pay as TP

OUT = GR.OUT
PAID_FROM = '2005-07-01'
FADE = 13.3                                  # teams: how fast a missed man stops being obvious (tests_day_grades.py refits it)
RANGES = (3, 7, 14, 22, 30, 45, 60)          # the pick ranges a pick is averaged over
KINDS = {'draft': 'draft', 'trade': 'trades', 'sign-and-trade': 'trades', 'signing': 'signings', 're-signing': 'kept', 'extension': 'kept'}


def rng(slot):
    return next((i for i, h in enumerate(RANGES) if slot <= h), len(RANGES) - 1)


def mean(x):
    x = list(x)
    return sum(x) / len(x) if x else 0.0


def missed(slot, value, after):
    """(points, who): the costliest man left on the board, each faded by how many teams passed on him too. after: [(slot, ten-season value, name)]."""
    m = max(((math.exp(-(s - slot - 1) / FADE) * (max(0.0, v) - max(0.0, value)), n) for s, v, n in after if s > slot), default=(0.0, None))
    return m if m[0] > 0 else (0.0, None)


def paid_trade(d):
    """{season: points} after pay, as projected that day; a man with no pay on file, or signed to be sent on, counts as fairly paid."""
    st, left = collections.defaultdict(float), 0
    for e in GR.BYTX.get(d['tx'], []):
        a = e['asset']
        if e['kind'] not in ('trade', 'sale') or not (a in d['in'] and e['to'] == d['team'] or a in d['out'] and e['from'] == d['team']):
            continue
        if a.startswith('player:'):
            x, _, why = TP.player(a, e['from'], d['agreed'], e, d['tx'])
        elif a.startswith('pick:'):
            x, _, why = TP.pick(a, d['agreed'])
        else:
            continue
        if why:
            left += 1
            continue
        for y, v in x.items():
            st[y] += v if e['to'] == d['team'] else -v
    return dict(st), left


def unpaid_trade(d):
    """The players and picks alone, for a trade from before pay is on file, without a man signed only to be sent on."""
    st, skip = collections.defaultdict(float), 0
    snt = sum(1 for e in GR.BYTX.get(d['tx'], []) if e['kind'] in ('trade', 'sale') and e['asset'].startswith('player:') and d['team'] in (e['to'], e['from'])
              and GR.signed_and_traded(e['asset'], GR.pos_of(e['asset'], d['tx'], e['kind'], e['from'], e['to'], e['date'])))
    if not snt:
        return dict(GR.at_seasons(d)), 0
    for e in GR.BYTX.get(d['tx'], []):
        a = e['asset']
        if e['kind'] not in ('trade', 'sale') or d['team'] not in (e['to'], e['from']):
            continue
        if a.startswith('player:') and GR.signed_and_traded(a, GR.pos_of(a, d['tx'], e['kind'], e['from'], e['to'], e['date'])):
            skip += 1
            continue
        for y, v in GR.expected(a, e['from'], d['agreed'], False)[0].items():
            st[y] += v if e['to'] == d['team'] else -v
    return dict(st), skip


def tot(st, y0):
    return sum(v * GR.w(y, y0) for y, v in st.items() if y0 <= y < y0 + GR.HORIZON)


def picks(D):
    """{decision id: (points against the average pick in that range, basis, who was missed)} and the scale of the old drafts."""
    dr = [d for d in D if d['type'] == 'draft']
    year = collections.defaultdict(list)
    for d in dr:
        year[d['agreed'][:4]].append((d['slot'], d['outcome'] or 0.0, d['player']))
    miss = {d['decision_id']: missed(d['slot'], d['outcome'] or 0.0, year[d['agreed'][:4]]) for d in dr}
    board = [d for d in dr if d['at_time'] is not None]
    done = [d for d in dr if int(d['agreed'][:4]) <= GR.NOW_SEASON - 5]                  # drafts with five seasons since: who was missed is known
    ab = {i: mean(d['at_time'] for d in board if rng(d['slot']) == i) for i in range(len(RANGES))}
    am = {i: mean(miss[d['decision_id']][0] for d in done if rng(d['slot']) == i) for i in range(len(RANGES))}
    both = [d for d in done if d['at_time'] is not None]
    sd = lambda x: (mean(v * v for v in x) - mean(x) ** 2) ** 0.5
    k = sd([d['at_time'] - ab[rng(d['slot'])] for d in both]) / sd([miss[d['decision_id']][0] - am[rng(d['slot'])] for d in both])
    out = {}
    for d in dr:
        i, m = rng(d['slot']), miss[d['decision_id']]
        out[d['decision_id']] = (d['at_time'] - ab[i], 'boards', None) if d['at_time'] is not None else (-k * (m[0] - am[i]), 'slot and who was left', m[1])
    return out, k


def build(D):
    P, k = picks(D)
    raw, info = {}, collections.Counter()
    for d in D:
        t, y0 = d['type'], GR.season_of(d['agreed'])
        if t not in KINDS or d.get('first_deal'):                      # a drafted man's first contract is the pick's (B481)
            continue
        if KINDS[t] == 'trades':
            if d['agreed'] >= PAID_FROM:
                st, left = paid_trade(d)
                raw[d['decision_id']] = (d, st, y0, 'after pay')
                info['men counted as fairly paid'] += left
            elif d.get('at_time') is not None:
                st, left = unpaid_trade(d)
                raw[d['decision_id']] = (d, st, y0, 'players and picks')
            else:
                raw[d['decision_id']] = (d, None, y0, 'no projection that far back')
        elif t == 'draft':
            v, basis, _ = P[d['decision_id']]
            Y = int(d['date'][:4])
            sh = GR.slot_seasons(Y, d['slot'], d['date'])
            s = sum(x * GR.w(y, Y + 1) for y, x in sh)
            raw[d['decision_id']] = (d, {y: v * x / s for y, x in sh} if s else {}, Y + 1, basis)
    # the average deal of each kind is what a GM is measured against. One credit a contract (two records can describe one signing)
    deals, seen = [], set()
    for d in sorted((d for d in D if KINDS.get(d['type']) in ('signings', 'kept') and d['agreed'] >= PAID_FROM and not d.get('first_deal')),
                    key=lambda d: (d['agreed'], d['type'] != 'signing')):
        g = SAL.contract_grade(d)
        if g and id(g) not in seen:
            seen.add(id(g))
            deals.append((d, {int(s['season'][:4]) + 1: s['grade'] or 0.0 for s in g['seasons']}, GR.season_of(d['agreed']), 'pay against the market'))
    for d, st, y0, basis in deals:
        raw[d['decision_id']] = (d, st, y0, basis)
    # a trade with no pay on file: what a side ahead on players has been worth after pay, in the trades that have both
    two = [(d['at_time'], tot(st, y0)) for d, st, y0, b in raw.values() if b == 'after pay' and d['type'] == 'trade' and d.get('at_time') is not None]
    shrink = sum(a * p for a, p in two) / sum(a * a for a, _ in two)
    out, early = {}, 0
    for i, (d, st, y0, basis) in raw.items():
        if st is None:
            out[i] = [None, None, basis]
            continue
        if basis == 'players and picks':
            st = {y: v * shrink for y, v in st.items()}
        t, e = TC.with_without(sorted(st.items()), d['team'], y0, 'at_time', as_of=d['agreed'])
        early += e
        out[i] = [tot(st, y0), t, basis]
    avg = {}
    for t in ('signing', 're-signing', 'extension'):
        ids = [d['decision_id'] for d, *_ in deals if d['type'] == t]
        avg[t] = [mean(out[i][j] for i in ids) for j in (0, 1)]
        for i in ids:
            out[i] = [out[i][0] - avg[t][0], out[i][1] - avg[t][1], out[i][2]]
    meta = {'shrink': round(shrink, 4), 'old_draft_scale': round(k, 4), 'fade': FADE, 'average_deal': {t: [round(a, 2), round(b, 5)] for t, (a, b) in avg.items()},
            'bases': dict(collections.Counter(b for *_, b in out.values())), **info, 'titles_on_the_first_curve': early,
            'missed': {i: m for i, (_, b, m) in P.items() if b != 'boards' and m}}
    return {i: [None if p is None else round(p, 2), None if t is None else round(t, 5), b] for i, (p, t, b) in out.items()}, meta


def main():
    D = json.load(open(os.path.join(OUT, 'gm_decisions.json')))
    G, meta = build(D)
    # both sides of a trade between teams add up to zero, or nothing is written
    side, n = collections.defaultdict(float), collections.Counter()
    for d in D:
        g = G.get(d['decision_id'])
        if d['type'] == 'trade' and g and g[2] == 'after pay':
            side[d['tx']] += g[0]
            n[d['tx']] += 1
    teams = {tx: {t for e in GR.BYTX[tx] if e['kind'] in ('trade', 'sale') for t in (e['to'], e['from'])} for tx in side}
    off = [tx for tx, v in side.items() if n[tx] == len(teams[tx]) and abs(v) > 1]
    print(f"{len(G)} moves; {meta}"[:900])
    print(f'both sides add up to zero: {sum(1 for tx in side if n[tx] == len(teams[tx])) - len(off)} of {sum(1 for tx in side if n[tx] == len(teams[tx]))}', off[:5])
    if off:
        raise SystemExit('day_grades: two sides that do not add up to zero')
    tmp = os.path.join(OUT, 'day_grades.json.tmp')
    json.dump({'meta': meta, 'grades': G}, open(tmp, 'w'), separators=(',', ':'), ensure_ascii=False)
    os.replace(tmp, os.path.join(OUT, 'day_grades.json'))


if __name__ == '__main__':
    main()
