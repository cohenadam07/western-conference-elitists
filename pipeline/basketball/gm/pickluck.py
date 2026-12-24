"""
pickluck.py: the part of a draft pick that was not the GM's doing (Adam, Dec 23, 2026: "it's not good enough yet"; and on
Dec 21, of Jon Horst: "he didn't even draft Giannis. He just inherited Giannis").

Two parts, both taken out of his score (gm5.py):
  the obvious pick   how likely another GM in that spot would have taken the same man, times what he brought the team above (or
                     below) what the slot usually brings. Victor Wembanyama: about 92%, so 8% of what he became is the pick's
                     credit. A bust anyone would have picked is forgiven by the same rule.
  the lottery        what the slot his team's own pick landed on is worth, less what its record alone was worth on May 1, before
                     the draw (1985 on). A man who drafts with another team's pick is treated the same: the draw was luck either way.

How likely another GM takes the same man comes from the drafts with a consensus board on file (consensus.py): how often GMs took the
best man left on the board, the second best, and so on, by where in the draft they picked and whether the boards agreed. Small
groups lean on the wider one (PRIOR picks' worth). A first pick every board had first is his own group (certain). Without a board nobody's opinion is on file, only that one GM took him: the
chance another would have is then the average over the same table. SURE names the first picks, in drafts without two boards, that a source
calls certain.
Beside each season's points stands the pay that came with them (pick_pay, lottery_pay), which gm5.py takes off them, now that
the contracts he signed are charged to him (payroll.py) and what he left counts only beyond its next pay: what the man was paid past his rookie deal, up to what he gave (paying him more was the GM's own
call), over what the man usually taken there is paid, and an early slot's rookie pay over a late one's.
A pick bought on draft night has none of this: trading up for a man is the GM's own call.

    python3 pickluck.py      # after grade.py -> out/gm_pick_luck.json {decision id: {same, board, pick: [[season, points]], lottery: [[season, points]],
                                              pick_pay, lottery_pay: the same shape}}
"""
import collections, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
PLACES = 9                                 # places on the board told apart; further down (or off it) counts as nobody else's pick
PRIOR = 5                                  # picks of the wider group mixed into a small one
LAST_LOTTERY_SLOT = 14
SURE = json.load(open(os.path.join(HERE, 'sure_picks.json')))['picks']        # {year: {br, source}}


def rates(seen):
    """seen: [(pick range, how split the boards were or None, place on the board or None)] -> {range or (range, split): the chance of each place}"""
    wide, narrow = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for b, sp, k in seen:
        k = PLACES if k is None else min(k, PLACES)
        wide[b][k] += 1
        if sp is not None:
            narrow[(b, sp)][k] += 1
    out = {b: [c[k] / sum(c.values()) for k in range(PLACES)] for b, c in wide.items()}
    for (b, sp), c in narrow.items():
        n = sum(c.values())
        out[(b, sp)] = [(c[k] + PRIOR * out[b][k]) / (n + PRIOR) for k in range(PLACES)]
    return out


def certain(firsts):
    """The chance a first pick every board had first, or a source calls certain, is taken first by another GM. firsts: [(how split
    the boards were, his place on the board)] of every first pick with two boards or more. Every one so far was, so it is counted
    as half a miss short of always (Jeffreys' rule), not mixed with drafts where the boards disagreed."""
    L = [k for sp, k in firsts if sp == 0]
    return (sum(k == 0 for k in L) + 0.5) / (len(L) + 1)


def same_pick(P, b, sp, k, sure=None):
    """The chance another GM in that spot takes the same man. k: his place among those left on the board; None with a board: off it.
    sure: what certain() says, for a man it covers."""
    if sure is not None:
        return sure
    if sp == 'no board':
        return sum(x * x for x in P[b])
    p = P.get((b, sp)) or P[b]
    return p[k] / sum(p) if k is not None and k < PLACES else 0.0


def held_share(career, held, seasons):
    """{season: the part of the man's season his drafting team had, or will by the chance it still has him}. A season too small
    to divide by carries the last one's."""
    out, sh = {}, 1.0
    for y in seasons:
        if career.get(y, 0.0) > 5:
            sh = max(0.0, min(1.0, held.get(y, 0.0) / career[y]))
            out[y] = sh
        else:
            out[y] = sh if y in held else 0.0
    return out


def main():
    import consensus as CO, grade as GR, payroll as PR, snapshots as SN
    from titles_dec import career_seasons
    D = [d for d in json.load(open(os.path.join(OUT, 'gm_decisions.json'))) if d['type'] == 'draft' and d.get('player_br') and d.get('slot')]
    STREAMS = json.load(open(os.path.join(OUT, 'decision_streams.json')))
    by = collections.defaultdict(list)
    for d in D:
        by[int(d['date'][:4])].append(d)
    spot, seen, firsts = {}, [], []
    for Y, L in by.items():
        b = CO.BOARDS.get(str(Y))
        rank = {c['br']: c['rank'] for c in b['consensus']} if b else {}
        gone = set()
        for d in sorted((d for d in L if d['slot'] <= 60), key=lambda d: d['slot']):
            left = sorted((x for x in rank if x not in gone), key=lambda x: (rank[x], x))
            bk = CO.bucket(d['slot'])
            if len(left) > CO.FIELD:
                k = left.index(d['player_br']) if d['player_br'] in left else None
                sp = CO.split_bucket(d.get('boards_split') or 0) if b['n_sources'] > 1 else None      # one board cannot disagree with itself
                seen.append((bk, sp, k))
                spot[d['decision_id']] = (bk, sp, k)
                if d['slot'] == 1 and sp is not None:
                    firsts.append((sp, k))
            else:
                spot[d['decision_id']] = (bk, 'no board', None)
            gone.add(d['player_br'])
    P, first = rates(seen), certain(firsts)
    print('first picks every board agreed on:', sum(sp == 0 for sp, _ in firsts), 'taken first:', sum(sp == 0 and k == 0 for sp, k in firsts), f'chance {first:.3f}')
    draw = {}                              # {(year, slot): the chance of each slot before the draw, for the team whose pick it was}
    for Y in by:
        if Y >= 1985:
            own, before = SN.own_slots(Y, 1), SN.slot_dist(Y, f'{Y}-05-01', 1)
            draw.update({(Y, s): before[t] for t, s in own.items() if s <= LAST_LOTTERY_SLOT and t in before})
    out = {}
    for d in D:
        if d['decision_id'] not in spot or (d.get('drafted_by') and d['drafted_by'] != d['team']):
            continue
        Y, did = int(d['date'][:4]), d['decision_id']
        bk, sp, k = spot[did]
        sure = d['slot'] == 1 and ((sp, k) == (0, 0) or sp in ('no board', None) and SURE.get(str(Y), {}).get('br') == d['player_br'])
        q = same_pick(P, bk, sp, k, first if sure else None)
        slot = dict(GR.slot_seasons(Y, d['slot'], d['date']))
        career = career_seasons(d['player_br'], Y)
        # until he left for nothing or was let go. A trade does not end it: what came back stood for him, and how the trade did is
        # graded on its own. Nothing for a man already on the team's books when it drafted him
        mine = dict(GR.career_held(f"player:{d['player_br']}", d['date'], tuple(sorted(career.items())))) if STREAMS.get(did) else {}
        sh = held_share(career, mine, sorted(slot))
        signed = PR.through(f"player:{d['player_br']}", GR.EV[f"player:{d['player_br']}"][-1][2]['to'], GR.TODAY) if Y + 14 > GR.NOW_SEASON else 0       # his deal's last season
        usual = PR.usual(slot, Y + 1, d['slot'], 1 if d['slot'] <= 30 else 2)
        cost = {}
        for y in slot:
            if y >= max(PR.FROM, Y + 1 + PR.TP.ROOKIE_YEARS) and y <= max(GR.NOW_SEASON, signed):
                p = PR.paid(d['player_br'], y, d['team'])
                cost[y] = q * sh[y] * (min(max(0.0, career.get(y, 0.0)), (p or 0.0) * PR.price(y)) - usual[y])
        lot, lot_cost, lot_net = collections.Counter(), collections.Counter(), collections.Counter()
        if (Y, d['slot']) in draw:
            lot.update(slot)
            lot_cost.update(usual)
            lot_net.update({y: PR.beyond(v) for y, v in slot.items()})
            for s, c in enumerate(draw[(Y, d['slot'])]):
                if s and c:
                    for y, v in GR.slot_seasons(Y, s, d['date']):
                        lot[y] -= c * v
                        lot_net[y] -= c * PR.beyond(v)
                    for y, v in PR.usual(dict(GR.slot_seasons(Y, s, d['date'])), Y + 1, s, 1).items():
                        lot_cost[y] -= c * v
            lot_cost = {y: v for y, v in lot_cost.items() if y <= max(GR.NOW_SEASON, Y + PR.TP.ROOKIE_YEARS)}
        out[did] = {'same': round(q, 3), 'board': sp != 'no board', **({'sure': True} if sure else {}),
                    'pick': [[y, round(sh[y] * q * (career.get(y, 0.0) - slot[y]), 2)] for y in sorted(slot)],
                    'lottery': [[y, round(v, 2)] for y, v in sorted(lot.items())],
                    'pick_pay': [[y, round(v, 2)] for y, v in sorted(cost.items())], 'lottery_pay': [[y, round(v, 2)] for y, v in sorted(lot_cost.items())],
                    # the same past the deal he is on: what he and the usual man give beyond their next pay
                    'pick_beyond': [[y, round(sh[y] * q * (PR.beyond(career.get(y, 0.0)) - PR.beyond(slot[y])), 2)] for y in sorted(slot)],
                    'lottery_beyond': [[y, round(v, 2)] for y, v in sorted(lot_net.items())]}
    json.dump(out, open(os.path.join(OUT, 'gm_pick_luck.json'), 'w'))
    top = sorted(((sum(v for _, v in x['pick'] + x['lottery']), i) for i, x in out.items()), reverse=True)
    name = {d['decision_id']: f"{d['player']} {d['team']} {d['date'][:4]}" for d in D}
    print(f"pick luck for {len(out)} picks; most: " + '; '.join(f'{name[i]} {v:+.0f}' for v, i in top[:4]) + '; least: ' + '; '.join(f'{name[i]} {v:+.0f}' for v, i in top[-3:]))


if __name__ == '__main__':
    main()
