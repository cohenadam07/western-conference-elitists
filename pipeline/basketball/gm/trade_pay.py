"""trade_pay.py — a trade after pay (Dec 22, 2026): what each side got beyond what the salaries it took on would have bought.

The value grade counts what a player gives. This one, shown beside it and never added to it, takes off his pay:

  after pay = value while his contract lasts, less the points a salary like his buys (pay_buys.py)

What a salary buys: the points that players worth that much gave, by the Value tab's price of a player (1.1, Dec 24, 2026; until then one price for
every point above the minimum, which charged a star's salary too little and a small one too much). So a man paid what he is worth counts nothing after pay, and
neither does a replacement player on the minimum.

Only seasons under contract count (after them he must be paid again, by whoever wants him): the season in progress by the share left
of it, at the time and as it turned out. A pick counts his four rookie-scale seasons at 120% of the scale of his slot; a second-round
pick at the minimum. Picks not yet used stand at the slot their value answers to. Swap rights and cash count nothing.
Trades from July 2005 on, where every player's contract is on file; the rest have none, with the reason.

    python3 trade_pay.py        # after grade.py -> out/trade_pay.json, out/trade_pay_report.txt
"""
import collections, datetime as dt, json, os
import numpy as np
import grade as GR
import control_model as CM
import pay_buys
import salary_slots as SAL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
VERSION = 'trade-pay-1.1'
ROOKIE_YEARS = 4
ERAS, FIRST = pay_buys.ERAS, pay_buys.ERAS[0][0]
TH = {int(k[:4]) + 1: v for k, v in json.load(open(os.path.join(SAL.DATA, '..', 'cba_thresholds.json')))['seasons'].items()}
LAST_SET = max(y for y, v in TH.items() if (v.get('salary_cap') or {}).get('value') and (v.get('rookie_scale') or {}).get('picks'))


def th(y):
    """The season's own lines, or the last season's that are set (as shares of its cap) for a season to come."""
    return TH[min(y, LAST_SET)]


def cap(y):
    return th(y)['salary_cap']['value']


def minimum(y, yos=0):
    """The minimum salary for his years of service, as a share of the cap."""
    m = (th(y).get('minimum_scale') or {}).get('yos') or {}
    v = m.get(str(min(yos, 10)))
    return v / cap(y) if v else 0.01


def era(y):
    return next(e for e in ERAS if e[0] <= y <= e[1])


BUYS = json.load(open(os.path.join(OUT, 'pay_buys.json')))


def bought(y, share):
    """The points a salary of this share of the cap buys that season, on the Value tab's price of a player (pay_buys.py)."""
    return pay_buys.buys(BUYS['%d-%d' % era(max(FIRST, y))], share)


SALARY = collections.defaultdict(dict)
DEAD = {}                                           # (player, season, team): what a team still owes a man it waived, this season and after
for (_b, _s, _t), _v in SAL._data()['sal'].items():
    SALARY[(_b, int(_s[:4]) + 1)][_t] = _v
for _c in json.load(open(os.path.join(SAL.DATA, 'contracts_current.json')))['contracts']:          # this season's and the ones after it
    for _s in _c['seasons'] or []:
        if _c.get('br_id') and _s.get('cap_hit') and not _s.get('dead_money'):
            SALARY[(_c['br_id'], int(_s['season'][:4]) + 1)].setdefault(_c['team'], _s['cap_hit'])
        elif _c.get('br_id') and _s.get('cap_hit'):
            DEAD[(_c['br_id'], int(_s['season'][:4]) + 1, _c['team'])] = _s['cap_hit']


def pay_share(br, y, team):
    """His pay for a season as a share of its cap, or None: the figure of the team that had him, else the largest on file."""
    v = SALARY.get((br, y))
    if not v:
        return None
    return v.get(SAL._team(team, y), max(v.values())) / cap(y)


def owed_after(br, y, team):
    """What a team pays for a season to a man it waived before it or during it, as a share of the cap; 0 with none on file."""
    t = SAL._team(team, y)
    return max(SALARY.get((br, y), {}).get(t, 0), DEAD.get((br, y, t), 0)) / cap(y)


SEASON_DAYS = {int(s[:4]) + 1: (min(d for v in t.values() for d in v), max(d for v in t.values() for d in v))
               for s, t in json.load(open(os.path.join(OUT, 'games.json'))).items() if any(t.values())}


def left_of(y, day):
    """The share of a season still to be played on a day. The season in progress ends when a usual one does, not at the last game on file."""
    if y not in SEASON_DAYS:
        return 1.0
    a, b = (dt.date.fromisoformat(x) for x in SEASON_DAYS[y])
    if y > GR.SN.proj.LAST_COMPLETE:
        p, q = (dt.date.fromisoformat(x) for x in SEASON_DAYS[GR.SN.proj.LAST_COMPLETE])
        b = a + (q - p)
    d = dt.date.fromisoformat(day)
    return 1.0 if d <= a else max(0.0, (b - d).days / max(1, (b - a).days)) if GR.season_of(day) == y else 0.0


def scale(y, slot, k):
    """Season k (1 to 4) of a first-rounder's rookie deal at 120% of the scale, as a share of the cap."""
    p = th(y - k + 1)['rookie_scale']['picks'].get(str(min(slot, 30))) if (th(y - k + 1).get('rookie_scale') or {}).get('picks') else None
    if not p:
        return None
    amt = p[k - 1] if k <= 3 else p[2] * (1 + p[3] / 100) if len(p) > 3 and p[3] else p[2]
    return 1.2 * amt / cap(y)


def slot_like(seasons, day):
    """The slot whose expected value (first five seasons, as known that day) is closest to a pick's."""
    v = sum(x for _, x in sorted(seasons.items())[:5])
    Y = min(seasons) - 1 if seasons else GR.season_of(day)
    return min(range(1, 61), key=lambda s: abs(sum(x for _, x in GR.slot_seasons(Y, s, day)[:5]) - v))


def pick_costs(first, slot, rnd):
    """{season: points his pay buys} over a rookie deal that starts in season `first`."""
    out = {}
    for k in range(1, ROOKIE_YEARS + 1):
        y = first + k - 1
        s = scale(y, slot, k) if rnd == 1 else minimum(y, k - 1)
        if s is None:
            return None
        out[y] = bought(y, s)
    return out


EXTENDED = collections.defaultdict(list)          # extensions in the decision log, by player: the day each was agreed
for _d in json.load(open(os.path.join(OUT, 'gm_decisions.json'))):
    if _d['type'] == 'extension':
        EXTENDED[_d['asset']].append(_d['agreed'])
SIGNED = collections.defaultdict(list)            # new deals as a free agent: the day, and the first season
for _c in SAL._load('grades')['contracts']:
    if _c['kind'] == 'signing':
        SIGNED[_c['br_id']].append((_c['signed'], int(_c['seasons'][0]['season'][:4]) + 1))


def contract(aid, frm, day):
    """Seasons left on the contract he was traded on, as signed by that day. The contract file runs a deal on into the next one when
    the same team signs him again (Chris Paul 2013, Kyrie Irving 2023), and starts it again on his new team without an extension
    already signed (Anthony Davis 2025): the first is cut at his next free-agent deal, the second carried through the extension."""
    L, _ = CM.contract(aid, frm, day)
    y0, br = GR.season_of(day), aid[7:]
    for d in EXTENDED.get(aid, ()):                           # an extension on record, from its first season as reported: the file has its
        if d <= day:                                          # seasons on the team he went to, or not at all (Aaron Gordon, traded in 2026)
            y1, n = SAL._data()['terms'].get((br, SAL._label(GR.season_of(d))), (0, 0))
            if n and y1 <= y0 + (L or 0) < y1 + n:
                L = y1 + n - y0
    if not L:
        return L
    after = [x for x in GR.EV[aid] if x[0] > day]
    ended = next((x[0] for x in after if x[2]['kind'] in ('waive', 'release')), '9999')
    new = [y for d, y in SIGNED.get(br, ()) if d > day and d < ended and y0 < y == GR.season_of(d) and not GR.SN.in_season(d)]
    if new and min(new) - y0 < L:
        return min(new) - y0
    for d in EXTENDED.get(aid, ()):
        if d <= day and not new:
            # it starts when the deal he was on that day ended; the contract file has its seasons on whichever team held him then
            team = next((x[2]['to'] for x in reversed(GR.EV[aid]) if x[0] <= d), frm)
            was, _ = CM.contract(aid, team, (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat())
            if GR.season_of(d) + max(1, was or 0) == y0 + L:       # an extension adds to a live deal, so at least one season was left (Jaren Jackson Jr. 2025: the file has none)
                k = {y for r in SAL._data()['control'].get(br, []) if r['status'] == 'available' and r['date'] >= d for y in range(int(r['season'][:4]) + 1, int(r['season'][:4]) + 1 + r['seasons_under_contract'])}
                while y0 + L in k:
                    L += 1
    return L


def never_signed(aid, y0):
    """His draft slot, for a man whose rights were traded and who had not signed in the NBA by that season; else None."""
    d = GR.drafts_of(aid)
    if not d or any((GR.vid_of(aid), y) in GR.VAL for y in range(1980, y0 + 1)) or any(b == aid[7:] and y <= y0 for b, y in SALARY):
        return None
    return max(d)[2]


def tot(st, y0):
    return sum(v * GR.w(y, y0) for y, v in st.items() if y0 <= y < y0 + GR.HORIZON)


def player(aid, frm, day, e, tx):
    """(at the time, as it turned out, reason): his value less his pay by season under contract."""
    br, pid = aid[7:], GR.pid_of(aid)
    y0 = GR.season_of(day)
    pos = GR.pos_of(aid, tx, e['kind'], e['from'], e['to'], e['date'])
    rw = GR.rights_window(aid, day)
    if rw:                                                     # draft rights: his slot, on the rookie scale
        c = pick_costs(rw[0] + 1, rw[1], 1 if rw[1] <= 30 else 2)
        if c is None:
            return None, None, 'no rookie scale on file'
        # (traded on in a later deal of its own: what he went on to give, since the draft grade stays with the team that picked him)
        s, u = dict(GR.slot_seasons(*rw, by_class=True)), dict(GR.slot_seasons(*rw) if GR.in_rights(aid, pos) else GR.held(aid, pos))
        return {y: s.get(y, 0.0) - c[y] for y in c}, {y: u.get(y, 0.0) - c[y] for y in c}, None
    if GR.signed_and_traded(aid, pos):
        return None, None, 'a sign-and-trade: his next contract was part of it'
    L = contract(aid, frm, day)
    if L is None:
        slot = never_signed(aid, y0)
        if slot is None:
            return None, None, 'a contract not on file'
        # rights to a man who had not signed: four seasons at his slot's rookie pay from the next season, as for a pick
        c = pick_costs(y0 + 1, slot, 1 if slot <= 30 else 2)
        if c is None:
            return None, None, 'no rookie scale on file'
        s, real = GR.pv(aid, day)[0], dict(GR.held(aid, pos))
        came = {y for y in c if (GR.vid_of(aid), y) in GR.VAL and y in real}
        return {y: s.get(y, 0.0) - v for y, v in c.items()}, {y: real[y] - c[y] for y in came}, None
    s = GR.pv(aid, day)[0]
    real = dict(GR.held(aid, pos))
    at, out = {}, {}
    for y in range(y0, y0 + L):
        p = pay_share(br, y, e['to'])
        if p is None:
            if y == y0 and left_of(y, day) == 0:
                continue
            return None, None, 'a salary not on file'
        f = left_of(y, day)
        c = bought(y, p) * f
        at[y] = s.get(y, 0.0) - c
        out[y] = c
    # as it turned out: the seasons he gave them on that contract, and its cost while he was theirs (in proportion to the
    # season's games, as the value is); traded on, his pay goes with him; waived, what is still owed stays
    end = GR.hold_ends(aid, pos)
    gone = GR.EV[aid][end][0] if end is not None else None
    waived = end is not None and GR.EV[aid][end][2]['kind'] in ('waive', 'release')
    st = {}
    for y, c in out.items():
        f = left_of(y, day)
        keep = 1.0 if gone is None or waived or GR.season_of(gone) > y else 0.0 if GR.season_of(gone) < y else 1 - left_of(y, gone) / f if f else 0.0
        st[y] = real.get(y, 0.0) - c * max(0.0, keep)
    return at, st, None


def pick(aid, day):
    a = GR.A[aid]
    if not a.get('year'):
        return None, None, 'a pick with no year on file'
    rnd = a.get('round') or 1
    s = GR.pv(aid, day)[0]
    if not s:
        return {}, {}, None
    dd = GR.DRAFT_DATE.get(a['year'])
    near = dd and a.get('overall') and 0 <= (dt.date.fromisoformat(dd) - dt.date.fromisoformat(day)).days <= 28      # the order is set
    c = pick_costs(a['year'] + 1, a['overall'] if near else slot_like(s, day), rnd)
    if c is None:
        return None, None, 'no rookie scale on file'
    at = {y: s.get(y, 0.0) - c[y] for y in c}
    conv = next((e for _, _, e in GR.EV[aid] if e['kind'] == 'conveyed'), None)
    if conv and a.get('overall'):
        r, slot, rnd = dict(GR.slot_seasons(a['year'], a['overall'], conv['date'])), a['overall'], 1 if a['overall'] <= 30 else 2
    elif any(e['to'] == 'RETIRED' for _, _, e in GR.EV[aid]):
        return at, {}, None                                    # never conveyed
    else:
        r = GR.pv(aid, GR.TODAY)[0]
        slot = slot_like(r, GR.TODAY) if r else 45
    c = pick_costs(a['year'] + 1, slot, rnd)
    return at, {y: r.get(y, 0.0) - c[y] for y in c} if c and r else {}, None


def build(decisions):
    out = {}
    for d in decisions:
        if d['type'] != 'trade' or d['agreed'] < '2005-07-01':
            continue
        y0 = GR.season_of(d['agreed'])
        moves = [e for e in GR.BYTX.get(d['tx'], []) if e['kind'] in ('trade', 'sale') and (e['asset'] in d['in'] and e['to'] == d['team'] or e['asset'] in d['out'] and e['from'] == d['team'])]
        at = turned = 0.0
        why, parts = None, []
        for e in moves:
            a, sg = e['asset'], 1 if e['to'] == d['team'] else -1
            if a.startswith('player:'):
                x, z, why = player(a, e['from'], d['agreed'], e, d['tx'])
            elif a.startswith('pick:'):
                x, z, why = pick(a, d['agreed'])
            else:
                continue
            if why:
                break
            at += sg * tot(x, y0)
            turned += sg * tot(z, y0)
            parts.append([a, sg, round(tot(x, y0), 1), round(tot(z, y0), 1)])
        out[d['decision_id']] = {'note': why} if why else {'at_time': None if d['at_time'] is None else round(at, 1), 'turned_out': round(turned, 1), 'parts': parts}
    return out


def main():
    D = json.load(open(os.path.join(OUT, 'gm_decisions.json')))
    P = build(D)
    json.dump({'version': VERSION, 'buys': BUYS, 'trades': P}, open(os.path.join(OUT, 'trade_pay.json'), 'w'))
    G = [(d, P[d['decision_id']]) for d in D if d['decision_id'] in P]
    ok = [(d, p) for d, p in G if 'note' not in p]
    rep = [f'{VERSION}: {len(ok)} of {len(G)} trade sides since July 2005', 'left out: ' + str(dict(collections.Counter(p['note'] for _, p in G if 'note' in p))),
           'points a salary buys, by share of the cap: ' + '; '.join(f"{e} " + ', '.join(f'{x:.0%} {v:.0f}' for x, v in p if x in (0.05, 0.1, 0.2, 0.3)) for e, p in BUYS.items())]
    sums = collections.defaultdict(lambda: [0.0, 0.0, 0])
    for d, p in ok:
        s = sums[d['tx']]
        s[0] += p['at_time'] or 0; s[1] += p['turned_out']; s[2] += 1
    sides = collections.Counter(d['tx'] for d, _ in G)
    whole = {t: s for t, s in sums.items() if s[2] == sides[t] and s[2] > 1}
    off = [t for t, s in whole.items() if abs(s[0]) > 1 or abs(s[1]) > 1]
    rep.append(f'both sides add up to zero: {len(whole) - len(off)} of {len(whole)}' + (f'; off: {off[:5]}' if off else ''))
    if off:
        raise SystemExit('\n'.join(rep) + '\ntrades after pay: two sides that do not add up to zero')
    a, t, v = (np.array(x, float) for x in zip(*[(p['at_time'], p['turned_out'], d['at_time']) for d, p in ok if p['at_time'] is not None and d['agreed'] < '2022-07']))
    rep.append(f'at the time v turned out (to June 2022): r {np.corrcoef(a, t)[0, 1]:.2f}, right side when 100+ apart {np.mean(np.sign(a[abs(a) >= 100]) == np.sign(t[abs(a) >= 100])):.0%} of {int((abs(a) >= 100).sum())}; r with the value grade {np.corrcoef(a, v)[0, 1]:.2f}')
    for key, lab in (('at_time', 'at the time'), ('turned_out', 'as it turned out')):
        rep += ['', f'most after pay, {lab}:'] + [f"  {d['date']} {d['team']} {p[key]:+.0f} (value {d[key]:+.0f}) {d['text'][:120]}" for d, p in sorted((x for x in ok if x[1][key] is not None), key=lambda x: -x[1][key])[:12]]
    open(os.path.join(OUT, 'trade_pay_report.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


if __name__ == '__main__':
    main()
