"""
tradeweb.py — every trade on file, joined by the pieces that moved (public/gms/web.json, the page's Trade web).

The unit is a STAY: one player, pick or swap right in one team's hands, from the way it came to the way it went. A trade is
the stays that end in it and the stays that begin in it; two trades are joined when a stay runs from one to the other.
A pick the team used becomes the man it took, and a swap right the pick it brought: one stay, under both names.
Only stays that touch a trade are written. Cash, exceptions, considerations and staff are not pieces that can be followed.
"""
import collections

KINDS = ('player', 'pick', 'swap')
CAME = {'drafted': 'drafted', 'sign': 'signed', 're-sign': 'signed', 'claim': 'claimed off waivers', 'expansion': 'expansion draft', 'sale': 'bought',
        'opening': 'on the team in 1979', 'repair': 'no arrival on file', 'swap exercised': 'pick swap'}


def leaves(P, moves, aid, pos, team):
    """build_page's exit, but a conditional pick that came straight back never left, and where the ledger has the team get the piece by trade again first, the stay ended at the gap before that."""
    ev, k = P.GR.EV.get(aid, []), P.exit_of(aid, pos, team)
    while k is not None and ev[k][2]['kind'] == 'trade' and moves.get((ev[k][2]['tx'], aid), (0, 0))[0] != team:
        back = next((j for j in range(k + 1, len(ev)) if ev[j][2]['tx'] == ev[k][2]['tx'] and ev[j][2]['to'] == team), None)
        k = P.exit_of(aid, back, team) if back is not None else None
    j = next((j for j in range(pos + 1, len(ev) if k is None else k) if ev[j][2]['kind'] == 'trade' and moves.get((ev[j][2]['tx'], aid), (0, 0))[1] == team and (pos < 0 or ev[j][2]['tx'] != ev[pos][2].get('tx'))), None)
    return k if j is None else next((i for i in range(j - 1, pos, -1) if ev[i][2]['from'] == team and ev[i][2]['to'] != team), k)


def life(P, moves, aid, pos, team, told=()):
    """What the stay that began at EV[aid][pos] turned into and how it ended: (last asset, its events used, end event).
    told: what other stays have followed already. A pick given for a better one under a swap right ends there when the right's own stay tells the rest."""
    GR, used = P.GR, [(aid, pos)]
    while True:
        ev, a = GR.EV.get(aid, []), GR.A.get(aid, {})
        k = leaves(P, moves, aid, pos, team)
        e = ev[k][2] if k is not None else None
        nxt = None
        if e and e['kind'] == 'swap exercised':
            nxt = next((x['asset'] for x in GR.BYTX[e['tx']] if x['to'] == team and x['from'] != team and x['kind'] == 'swap exercised'), None)
            j = P.at(nxt, e['tx'], team) if nxt else None
            if (nxt, j) in told:
                return aid, used, k, e
        elif e and e['kind'] == 'conveyed' and a.get('became'):
            nxt = f"player:{a['became']}"
            j = next((j for j, x in enumerate(GR.EV.get(nxt, [])) if x[2]['kind'] == 'drafted' and x[2]['to'] == team), None)
        if nxt is None or j is None or (nxt, j) in used:
            return aid, used, k, e
        aid, pos = nxt, j
        used.append((nxt, j))


def build(P):
    """P is build_page: its GR (the ledger), names, points and exits."""
    GR = P.GR
    order = sorted((a for a, x in GR.A.items() if x.get('kind') in KINDS and GR.EV.get(a)), key=lambda a: (-KINDS.index(GR.A[a]['kind']), a))
    moves = net(GR)
    ended = set()
    taken, stays = set(), []                              # (swaps, then picks, then players: a stay that carries on is told once)

    def add(aid, pos, team, came):
        last, used, k, e = life(P, moves, aid, pos, team, taken)
        taken.update(used)
        d0 = GR.EV[aid][pos][0] if pos >= 0 else None
        first = GR.EV[aid][pos][2] if pos >= 0 else {}
        t0 = first['tx'] if came is None and first.get('kind') == 'trade' else None
        t1 = e['tx'] if e and e['kind'] == 'trade' else None
        if t1 and not t0 and (t1, last, team) in ended:      # (two trades of one day filed the wrong way round: that move is told already)
            return k
        if t0 or t1:
            ended.add((t1, last, team))
            a = GR.A[last]
            s = {'in': aid, 'out': last, 'team': team, 'from': d0, 'to': e['date'] if e else None, 't0': t0, 't1': t1,
                 'came': None if t0 else came or CAME.get(first.get('kind'), first.get('kind'))}
            if s['came'] == 'drafted' and GR.A[aid].get('drafted'):
                s['came'] = f"drafted No. {GR.A[aid]['drafted'][1]}"
            if last != aid and GR.A[used[-2][0]].get('overall') and a.get('kind') == 'player':
                s['no'] = GR.A[used[-2][0]]['overall']
            if a['kind'] == 'player' and (last, used[-1][1]) != (aid, -1):      # (no arrival on file: no telling which seasons were theirs)
                s['pts'] = P.stay_points(last, team, GR.EV[last][used[-1][1]][0], e['date'] if e else GR.TODAY)
            if not e:
                here = (GR.active(GR.vid_of(last)) or GR.season_of(GR.EV[last][used[-1][1]][0]) >= GR.CUR) if a['kind'] == 'player' else (a.get('year') or 9999) >= GR.CUR
                s['went'] = 'here' if here else 'left, no date on file' if a['kind'] == 'player' else 'no record of its use'
            elif not t1:
                s['went'] = (f"used on {a['became_name']}, No. {a['overall']}" if a.get('became_name') else 'used') if e['kind'] == 'conveyed' else 'left, how is not on file' if e['kind'] == 'repair' else P.OUT_KINDS.get(e['kind'], 'left as a free agent')
            stays.append(s)
        return k

    for aid in order:
        ev, a = GR.EV[aid], GR.A[aid]
        own = a.get('original_owner') if a['kind'] == 'pick' else None
        done = {}                                         # team -> the event its running stay ends at
        t = ev[0][2]['from']
        if ev[0][2]['kind'] == 'trade' and t not in P.PLACES:      # a team's own pick, a right made in the trade, a man there before the ledger opens
            done[t] = add(aid, -1, t, 'its own pick' if own == t else 'made in the trade' if a['kind'] == 'swap' else 'on the team in 1979' if ev[0][0] < '1980-07-01' else 'whose pick it was is not on file' if a['kind'] == 'pick' else 'no arrival on file')
        for j, (day, _, e) in enumerate(ev):
            t = e['to']
            if t in P.PLACES or not t or e['from'] == t or (aid, j) in taken or t in done and (done[t] is None or done[t] > j):
                continue
            if e['kind'] == 'trade' and moves.get((e['tx'], aid), (0, 0))[1] != t:      # (a team it only passed through)
                continue
            done[t] = add(aid, j, t, None)
    return write(P, stays, moves)


def net(GR):
    """{(trade, piece): (from, to)}: a piece sent through a third team in one trade is told as the one move it was."""
    legs = collections.defaultdict(list)
    for e in GR.E:
        if e['kind'] == 'trade' and GR.A.get(e['asset'], {}).get('kind') in KINDS:
            legs[(e['tx'], e['asset'])].append((e['from'], e['to']))
    out = {}
    for k, L in legs.items():
        a, b = [x for x, _ in L], [y for _, y in L]
        start, end = [x for x in a if x not in b], [y for y in b if y not in a]
        if len(start) == len(end) == 1:
            out[k] = (start[0], end[0])
        elif start or end:
            raise SystemExit(f'trade web gate: {k} moves {L}')
    return out


def chain(stays, team):
    """The longest run of trades that leads to something the team has today: each piece was part of what brought the next.
    Of two as long, one that starts and ends with a player first,
    then the one whose players gave the team more. Indexes into the stays, oldest first."""
    ends = collections.defaultdict(list)
    for i, s in enumerate(stays):
        if s['team'] == team and s['t1']:
            ends[s['t1']].append(i)
    best = {}

    def back(t):                                          # (a piece leaves after it came, so a trade's own chain never comes back to it)
        if t not in best:
            runs = [(back(stays[i]['t0']) if stays[i]['t0'] else (0, stays[i]['out'].startswith('player:'), 0, []), i) for i in ends[t]]
            best[t] = max(((n + 1, man, round(p + (stays[i].get('pts') or 0), 1), c + [i]) for (n, man, p, c), i in runs), default=(0, False, 0, []))
        return best[t]
    today = [(i, s) for i, s in enumerate(stays) if s['team'] == team and s.get('went') == 'here' and s['t0']]
    return max(((n, s['out'].startswith('player:'), man, p + (s.get('pts') or 0), c + [i]) for i, s in today for n, man, p, c in [back(s['t0'])]), default=(0, 0, 0, 0, []))[-1]


def write(P, stays, moves):
    GR = P.GR
    have = {(s['t1'], s['out'], s['team']) for s in stays if s['t1']} , {(s['t0'], s['in'], s['team']) for s in stays if s['t0']}
    lost = 0
    for (tx, a), (frm, to) in moves.items():              # the gate: each piece the ledger moves leaves one stay and begins another
        for side, team, got in (('out', frm, have[0]), ('in', to, have[1])):
            if (tx, a, team) not in got:
                lost += 1
                print('trade web: no stay', side, tx, a, team)
    ends, starts = [s for s in stays if s['t1']], [s for s in stays if s['t0']]
    for s in ends:
        if moves.get((s['t1'], s['out']), (0, 0))[0] != s['team']:
            lost += 1
            print('trade web: a stay the ledger does not end there', s)
    if len(ends) != len(moves) or len(starts) != len(moves):
        print('trade web:', len(ends), 'ends and', len(starts), 'starts for', len(moves), 'moves')
        lost += 1
    if lost:
        raise SystemExit(f'trade web gate: {lost} pieces of {len(moves)} have no stay')
    txs = sorted({tx for tx, _ in moves}, key=lambda t: (GR.BYTX[t][0]['date'], t))
    extra = lambda t: sorted({GR.A.get(e['asset'], {}).get('kind') for e in GR.BYTX[t] if e['kind'] == 'trade'} - set(KINDS) - {None})
    ti = {t: i for i, t in enumerate(txs)}
    aids = sorted({a for s in stays for a in (s['in'], s['out'])})
    ai = {a: i for i, a in enumerate(aids)}
    ids = collections.Counter(P.pid_num(a) for a, x in GR.A.items() if x.get('kind') == 'player')
    pid = {a: P.pid_num(a) for a in aids if ids[P.pid_num(a)] == 1}      # (namesakes share an NBA id in the crosswalk: no link rather than the wrong man's page)
    teams = sorted({s['team'] for s in stays})
    names = {}
    for t in teams:
        run = names[P.TCODE.canon(t)] = []
        for y in range(1980, GR.NOW_SEASON + 1):
            n = P.team_name(t, f'{y - 1}-12-01')
            if not run or run[-1][1] != n:
                run.append([y, n])
    stays.sort(key=lambda s: (s['from'] or s['to'], s['in'], s['team'], s['to'] or '9'))
    up = {t: t for t in txs}                              # trades joined by a piece they share, under either of its names

    def root(t):
        while up[t] != t:
            up[t] = up[up[t]]
            t = up[t]
        return t
    held = collections.defaultdict(list)
    for s in stays:
        for a in {s['in'], s['out']}:
            held[a] += [t for t in (s['t0'], s['t1']) if t]
    for L in held.values():
        for t in L[1:]:
            up[root(t)] = root(L[0])
    joined = max(collections.Counter(root(t) for t in txs).values())
    return {'through': GR.TODAY, 'moves': len(moves), 'joined': joined, 'names': names, 'chains': {P.TCODE.canon(t): c for t in teams if (c := chain(stays, t))},
            'assets': [[P.piece(a), KINDS.index(GR.A[a]['kind']), pid.get(a) or 0] + ([] if pid.get(a) else [a.split(':', 1)[1]]) for a in aids],
            'trades': [[t, GR.BYTX[t][0]['date'], extra(t)] for t in txs],
            'stays': {'team': [P.TCODE.canon(s['team']) for s in stays],
                      **{k: [f(s) for s in stays] for k, f in {
                          'in': lambda s: ai[s['in']], 'out': lambda s: ai[s['out']], 'from': lambda s: s['from'], 'to': lambda s: s['to'],
                          't0': lambda s: ti[s['t0']] if s['t0'] else -1, 't1': lambda s: ti[s['t1']] if s['t1'] else -1,
                          'came': lambda s: s['came'], 'went': lambda s: s.get('went'), 'pts': lambda s: s.get('pts'), 'no': lambda s: s.get('no')}.items()}}}
