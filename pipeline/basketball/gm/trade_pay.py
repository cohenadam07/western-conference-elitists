"""trade_pay.py — a trade after pay (Dec 22, 2026): what each side got beyond what the salaries it took on would have bought.

The value grade counts what a player gives. This one, shown beside it and never added to it, takes off his pay:

  after pay = value while his contract lasts, less the points his pay above the minimum buys at the going price

The going price of a point: over the era's negotiated contracts (gm_feed/contract_grades.json: signings and extensions, no minimum or
maximum deal), all pay above the minimum divided by all the points projected on the day, each season as a share of its cap. So the
average contract is worth zero after pay, and so is a replacement player on the minimum. It runs through zero on purpose: the signing
grade's market line starts at about 5% of the cap for a zero-point player, which would credit a team for every minimum body it took in.

Only seasons under contract count (after them he must be paid again, by whoever wants him): the season in progress by the share left
of it, at the time and as it turned out. A pick counts his four rookie-scale seasons at 120% of the scale of his slot; a second-round
pick at the minimum. Picks not yet used stand at the slot their value answers to. Swap rights and cash count nothing.
Trades from July 2005 on, where every player's contract is on file; the rest have none, with the reason.

    python3 trade_pay.py        # after grade.py -> out/trade_pay.json, out/trade_pay_report.txt
"""
import collections, datetime as dt, json, os
import numpy as np
import classes
import grade as GR
import control_model as CM
import salary_slots as SAL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
VERSION = 'trade-pay-1.0'
ROOKIE_YEARS = 4
ERAS = ((2006, 2011), (2012, 2017), (2018, 2023), (2024, 2099))          # one collective bargaining agreement each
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


def going_price():
    """{era: share of the cap per point}: pay above the minimum over points projected, negotiated seasons."""
    pay, pts, n = collections.Counter(), collections.Counter(), collections.Counter()
    for c in SAL._load('grades')['contracts']:
        for s in c['seasons']:
            y = int(s['season'][:4]) + 1
            if s['type'] != 'negotiated' or s['projected'] is None or y > LAST_SET:
                continue
            e = era(y)
            pay[e] += s['pay'] / cap(y) - minimum(y, 5)
            pts[e] += s['projected']
            n[e] += 1
    return {e: pay[e] / pts[e] for e in pay}, n


PRICE, PRICE_N = going_price()


def price(y):
    return PRICE[era(y)]


SALARY = collections.defaultdict(dict)
for (_b, _s, _t), _v in SAL._data()['sal'].items():
    SALARY[(_b, int(_s[:4]) + 1)][_t] = _v
for _c in json.load(open(os.path.join(SAL.DATA, 'contracts_current.json')))['contracts']:          # this season's and the ones after it
    for _s in _c['seasons'] or []:
        if _c.get('br_id') and _s.get('cap_hit') and not _s.get('dead_money'):
            SALARY[(_c['br_id'], int(_s['season'][:4]) + 1)].setdefault(_c['team'], _s['cap_hit'])


def pay_share(br, y, team):
    """His pay for a season as a share of its cap, or None: the figure of the team that had him, else the largest on file."""
    v = SALARY.get((br, y))
    if not v:
        return None
    return v.get(SAL._team(team, y), max(v.values())) / cap(y)


SEASON_DAYS = {int(s[:4]) + 1: (min(d for v in t.values() for d in v), max(d for v in t.values() for d in v))
               for s, t in json.load(open(os.path.join(OUT, 'games.json'))).items() if any(t.values())}


def left_of(y, day):
    """The share of a season still to be played on a day."""
    if y not in SEASON_DAYS:
        return 1.0
    a, b = (dt.date.fromisoformat(x) for x in SEASON_DAYS[y])
    d = dt.date.fromisoformat(day)
    return 1.0 if d <= a else max(0.0, (b - d).days / max(1, (b - a).days)) if GR.season_of(day) == y else 0.0


def scale(y, slot, k):
    """Season k (1 to 4) of a first-rounder's rookie deal at 120% of the scale, as a share of the cap."""
    p = th(y - k + 1)['rookie_scale']['picks'].get(str(min(slot, 30))) if (th(y - k + 1).get('rookie_scale') or {}).get('picks') else None
    if not p:
        return None
    amt = p[k - 1] if k <= 3 else p[2] * (1 + p[3] / 100) if len(p) > 3 else p[2]
    return 1.2 * amt / cap(y)


def slot_like(seasons, day):
    """The slot whose expected value (first five seasons, as known that day) is closest to a pick's."""
    v = sum(x for _, x in sorted(seasons.items())[:5])
    Y = min(seasons) - 1 if seasons else GR.season_of(day)
    return min(range(1, 61), key=lambda s: abs(sum(x for _, x in GR.slot_seasons(Y, s, day)[:5]) / (classes.class_factor(Y, s) if s <= 30 else 1) - v))


def pick_costs(first, slot, rnd):
    """{season: points his pay buys} over a rookie deal that starts in season `first`."""
    out = {}
    for k in range(1, ROOKIE_YEARS + 1):
        y = first + k - 1
        s = scale(y, slot, k) if rnd == 1 else minimum(y, k - 1)
        if s is None:
            return None
        out[y] = max(0.0, s - minimum(y, k - 1)) / price(max(2006, y))
    return out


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
        s = dict(GR.slot_seasons(*rw))
        st = {y: s.get(y, 0.0) - c[y] for y in c}
        return st, st, None
    if GR.signed_and_traded(aid, pos):
        return None, None, 'a sign-and-trade: his next contract was part of it'
    L, _ = CM.contract(aid, frm, day)
    if L is None:
        return None, None, 'a contract not on file'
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
        c = max(0.0, p - minimum(y, CM.years_in(pid, y))) / price(max(2006, y)) * f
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
    c = pick_costs(a['year'] + 1, slot_like(s, day), rnd)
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
    json.dump({'version': VERSION, 'price': {f'{a}-{b}': round(v, 7) for (a, b), v in PRICE.items()}, 'trades': P}, open(os.path.join(OUT, 'trade_pay.json'), 'w'))
    G = [(d, P[d['decision_id']]) for d in D if d['decision_id'] in P]
    ok = [(d, p) for d, p in G if 'note' not in p]
    rep = [f'{VERSION}: {len(ok)} of {len(G)} trade sides since July 2005', 'left out: ' + str(dict(collections.Counter(p['note'] for _, p in G if 'note' in p))),
           'price of a point, dollars at the 2026-27 cap: ' + ', '.join(f'{a}-{b} ${v * cap(2027):,.0f} (n {PRICE_N[(a, b)]})' for (a, b), v in PRICE.items())]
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
