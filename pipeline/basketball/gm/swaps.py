"""
swaps.py — what a right to swap picks is worth.

The holder of a swap right may take another team's pick for one he holds. It is worth what the better slot is expected to
bring over the holder's own, and never less than nothing, because he need not use it.

  on a day       the pick model's own simulated drafts (lottery.simulate: every team's finish, the lottery, that year's rules),
                 the same ones a pick is priced from. In each draft both picks land together, in one table, so two teams that
                 share a season share its order: when the pick he may take lands higher than the one he gives, he gains the
                 difference on the pick curve as of the day. The average over the drafts is the value.
  control        the two sides are weighed apart, each as a pick is (control_model.pick_weights), then subtracted.
  as it turned   the slot taken less the slot given, at their expectation once the draft is held; nothing when the right was
  out            not used; while it is still open, the value today. A right given back before its draft: what it would have
                 brought.
  who pays       the team that owes it loses exactly what the holder gains.
  terms          swaps.json: which picks (some rights are over the worst or best of several teams'), protections, the source of
                 each, and the corrections to how the trade pages list swaps. Not listed there: the other team's own first or
                 second for the holder's own. A right whose terms no source makes clear is worth nothing here (unpriced).

    python3 swaps.py            # -> out/swaps_report.txt: every right, and how the pricing did on drafts since held
"""
import collections, itertools, json, os, re, sys
from functools import lru_cache
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
VERSION = 'swaps-1.0'
DRAWS = 1000
NONE = 99                      # no pick: a protected one, or one that is not there to be taken
RIGHTS = json.load(open(os.path.join(HERE, 'swaps.json')))['rights']


def _sn():
    import snapshots
    return snapshots


# ------------------------------------------------------------------ the terms
def listed(date, year, rnd, frm, to):
    return next((r for r in RIGHTS if (r['trade'], r['year'], r['round'], r['from'], r['to']) == (date, year, rnd, frm, to)), None)


def slots_of(expr, slot):
    """The slot (1-30) an expression comes to in each simulated draft: a team's own pick, one with a condition, or the best,
    worst or next to worst of several (those not there are passed over). slot: {team: array}."""
    if expr == 'none':
        return None
    if isinstance(expr, str):
        return slot[expr]
    if isinstance(expr, dict):
        s = slot[expr['team']]
        if 'protected' in expr:
            s = np.where(s <= expr['protected'], NONE, s)
        if 'only_top' in expr:
            s = np.where(s > expr['only_top'], NONE, s)
        return s
    m = np.sort(np.stack([slots_of(x, slot) for x in expr[1:]]), axis=0)       # best first, the ones not there last
    n = (m < NONE).sum(axis=0)
    i = {'best': np.zeros_like(n), 'worst': np.maximum(n - 1, 0), 'next to worst': np.maximum(n - 2, 0)}[expr[0]]
    return np.take_along_axis(m, i[None], axis=0)[0]


@lru_cache(maxsize=1024)
def drafts(Y, as_of):
    """{team: its first-round slot in each simulated draft}: snapshots.slot_dist's simulation, kept draft by draft."""
    SN, orders = _sn(), []
    first = None
    if Y == 2027 and '2026' in SN.WD and as_of >= SN.LOTTERY_2026:
        v = SN.WD['2026']['picks'].get('1')
        first = (v['from'] or v['team']) if v else None
    SN.lottery.simulate(SN.LR, SN.FITS, SN.M, Y, as_of, n=DRAWS, seed=Y, banned_first=first, orders=orders)
    at = {t: np.zeros(DRAWS, int) for t in orders[0]}
    for i, o in enumerate(orders):
        for s, t in enumerate(o, 1):
            at[t][i] = s
    return at


# ------------------------------------------------------------------ the value on a day
@lru_cache(maxsize=65536)
def _sides(Y, rnd, take, give, as_of):
    SN = _sn()
    cm, early = SN.cmodel(SN.origin(as_of) or 1985)
    curve = np.array(cm['by_season_after_draft'])                     # [season after the draft][slot - 1]
    slot = drafts(Y, as_of)
    t, g = slots_of(json.loads(take), slot), slots_of(json.loads(give), slot)
    use = t < NONE if g is None else (t < NONE) & (g < NONE) & (t < g)
    p, off = float(use.mean()), 30 * (rnd == 2)
    if not p:
        return 0.0, (), (), early, cm['version']
    T = curve[:, t[use] - 1 + off].mean(axis=1)
    G = curve[:, g[use] - 1 + off].mean(axis=1) if g is not None else np.zeros(len(curve))
    return p, tuple(T.tolist()), tuple(G.tolist()), early, cm['version']


def sides(a, as_of):
    """(chance it is used, what the pick taken then brings and what the one given would have, by season after the draft, early
    era, model). a: the ledger's swap asset."""
    if a.get('unpriced') or not a.get('year'):
        return 0.0, (), (), False, None
    A_, B_ = a['teams']
    return _sides(a['year'], a.get('round') or 1, json.dumps(a.get('take') or A_), json.dumps(a.get('give') or B_), as_of)


def seasons(a, as_of):
    """({season: value}, early era, model) of a swap right on a day: grade.pv."""
    p, T, G, early, m = sides(a, as_of)
    return {a['year'] + k: p * (t - g) for k, (t, g) in enumerate(zip(T, G), 1)}, bool(early), m and f"{m} + {_sn().LFITS['version']} + {VERSION}"


def weights(a, as_of, y0, years, step, M=None):
    """Expected control of a right, season by season: the man taken and the man given up are each kept as any pick's is
    (step: control_model._rookie_step), and the weight is what makes the difference of the two come out."""
    p, T, G, _, _ = sides(a, as_of)
    first, wt, wg, out = (a.get('year') or y0) + 1, 1.0, 1.0, {}
    for z in range(y0, max(y0, first) + years):
        n = z - first
        t, g = (T[n], G[n]) if 0 <= n < len(T) else (0.0, 0.0)
        wt *= step(a.get('year') or 0, a.get('round') or 1, n, t, y0, M)
        wg *= step(a.get('year') or 0, a.get('round') or 1, n, g, y0, M)
        out[z] = (t * wt - g * wg) / (t - g) if abs(t - g) > 1e-9 else wt
    return out


# ------------------------------------------------------------------ as it turned out
def turned_out(a, slot, day):
    """[(season, value)] of a right whose draft order is known: the slot taken less the slot given (slot(year, overall, day) is
    grade.slot_seasons or a weighted form of it); nothing when it was not used."""
    if not a.get('took'):
        return ()
    out = collections.Counter(dict(slot(a['year'], a['took'][0], day)))
    for y, v in slot(a['year'], a['took'][1], day):
        out[y] -= v
    return tuple(sorted(out.items()))


# ------------------------------------------------------------------ in a trade the page lists as two picks
def paired(date, moves, overall):
    """The rights of a trade that the ledger keeps as two whole picks (swaps.json, paired): [(the right as a swap asset, the two
    assets it replaces)]. On the day, nobody was giving up a pick: one team got a choice."""
    out = []
    for r in RIGHTS:
        if r.get('how') == 'paired' and r['trade'] == date:
            two = [next((e['asset'] for e in moves if (e['from'], e['to']) == ft and e['asset'].startswith(f"pick:{r['year']}:") and overall(e['asset']) == ov), None)
                   for ft, ov in (((r['from'], r['to']), r['used'][0]), ((r['to'], r['from']), r['used'][1]))]
            if all(two):
                out.append(({'kind': 'swap', 'year': r['year'], 'round': r['round'], 'teams': [r['from'], r['to']], 'take': r.get('take'), 'give': r.get('give'),
                             'holder': r['to']}, tuple(two)))
    return out


# ------------------------------------------------------------------ the ledger's side (ledger.swaps_in)
IS_SWAP = r'right to swap|swap rights|option to swap|duty to swap|^\W*a swap\W*$'


DONE = set()                   # the corrections made this run


def missed(until=None):
    """Corrections that found no trade to correct (all of them must, up to the as-of day)."""
    want = {(r['trade'], r['year'], r['from'], r['to'], w) for r in RIGHTS for w, d in (('terms', r['trade'] if r.get('how') else None), ('back', r.get('back'))) if d and d <= (until or '9999')}
    return sorted(want - DONE)


def correct(p, overalls):
    """Put a trade's swap rights right, by swaps.json, before the ledger reads its items: a right the page lists as whole picks
    becomes one, a whole pick read as a right goes back, a missing right is added. overalls: {year: {player id: overall}}.
    Every correction must find what it corrects, or the build stops."""
    legs = p['legs']
    for r in RIGHTS:
        if r.get('back') == p['date'] and {r['from'], r['to']} <= {t for lg in legs for t in (lg['from'], lg['to'])}:
            lg = next(lg for lg in legs if (lg['from'], lg['to']) == (r['to'], r['from']))
            lg['items'].append({'kind': 'swap back', 'year': r['year'], 'round': r['round'], 'teams': [r['from'], r['to']], 'pos': 0, 'note': r['why']})
            DONE.add((r['trade'], r['year'], r['from'], r['to'], 'back'))
        if r['trade'] != p['date'] or not r.get('how') or not {r['from'], r['to']} <= {t for lg in legs for t in (lg['from'], lg['to'])}:
            continue
        DONE.add((r['trade'], r['year'], r['from'], r['to'], 'terms'))
        A_, B_, y, rnd, used = r['from'], r['to'], r['year'], r['round'], r.get('used')
        num = lambda it: overalls.get(y, {}).get(it.get('became'))
        here = [(lg, it) for lg in legs if {lg['from'], lg['to']} == {A_, B_} for it in lg['items'] if it['kind'] in ('pick', 'swap') and it.get('year') == y and (it.get('round') or 1) == rnd]
        if r['how'] in ('pick', 'paired'):
            hit = [it for lg, it in here if num(it) in (used or [r.get('overall')])]
            if len(hit) != (2 if used else 1):
                raise SystemExit(f"swaps.json: {r['trade']} {A_} {B_} {y}: {len(hit)} of its picks found")
            for it in hit:
                it.update(kind='pick', whole=True)
            continue
        gone = [] if r.get('add') else [it for lg, it in here if (num(it) in used if used and not r.get('unnamed') else not it.get('became')) or it['kind'] == 'swap' or re.search(IS_SWAP, it.get('note') or '', re.I)]
        if not gone and not r.get('add'):
            raise SystemExit(f"swaps.json: {r['trade']} {A_} {B_} {y}: nothing to correct found")
        for lg in legs:
            lg['items'] = [it for it in lg['items'] if not any(it is x for x in gone)]
        new = {'kind': 'swap', 'year': y, 'round': rnd, 'teams': [A_, B_], 'pos': 0, 'note': 'did not convey' if r.get('unused') else None, 'stated': r.get('why')}
        if used:
            by = {ov: pid for pid, ov in overalls[y].items()}
            new.update(picks={A_: by[used[0]], B_: by[used[1]]}, resolved_note=r['why'])
        lg = next((lg for lg in legs if (lg['from'], lg['to']) == (A_, B_)), None)
        if lg is None:
            lg = {'from': A_, 'to': B_, 'items': []}
            legs.append(lg)
        lg['items'].append(new)


def terms(date, year, rnd, teams):
    """What swaps.json says of a right, for its ledger asset."""
    r = listed(date, year, rnd, *teams) or {}
    return {k: r[k] for k in ('take', 'give', 'unpriced', 'unknown_protection', 'source') if r.get(k)} | ({'why': r['why']} if r.get('why') else {})


# ------------------------------------------------------------------ how it did
WHEN = (('three seasons ahead', lambda Y: f'{Y - 4}-10-01', 3), ('a season ahead', lambda Y: f'{Y - 2}-10-01', 1), ('before the season', lambda Y: f'{Y - 1}-10-01', 0), ('February 1', lambda Y: f'{Y}-02-01', 0))


def evaluate():
    """Every pair of teams in every draft 1992-2026 as if one held a right on the other: what the right was priced at against the
    gain at the slots they then got, on the same curve. Beside the two simpler prices: the gap between the two picks' expected
    values when the other is ahead (no option value), and the two slots drawn apart (no shared table)."""
    SN, rep, rows = _sn(), [], []
    rep.append(f'{VERSION}. Every ordered pair of teams, drafts 1992-2026: a right on the other team\'s own first, priced on the day, against the gain at the slots drawn (ten-season points).')
    for label, when, k in WHEN:
        P, S, I, R, yr = [], [], [], [], []
        for Y in range(1992, 2027):
            as_of = when(Y)
            cm, _ = SN.cmodel(SN.origin(as_of) or 1985)
            c = np.array(cm['by_season_after_draft']).sum(axis=0)[:30]
            own = {}
            for ov, v in SN.WD[str(Y)]['picks'].items():
                if v['round'] == 1 and (v['from'] or v['team']):
                    own.setdefault(v['from'] or v['team'], int(ov))
            at = drafts(Y, as_of)
            V = {t: c[np.minimum(s, 30) - 1] for t, s in at.items() if t in own}
            H = {t: np.bincount(np.minimum(at[t], 30), minlength=31)[1:] / DRAWS for t in V}
            up = np.maximum(c[:, None] - c[None, :], 0.0)
            for a, b in itertools.permutations(V, 2):
                P.append(np.maximum(V[a] - V[b], 0).mean()); S.append(max(0.0, V[a].mean() - V[b].mean())); I.append(H[a] @ up @ H[b])
                R.append(max(0.0, c[min(own[a], 30) - 1] - c[min(own[b], 30) - 1])); yr.append(Y)
        P, S, I, R, yr = map(np.array, (P, S, I, R, yr))
        mse = lambda x: float(((x - R) ** 2).mean())
        rng, ys = np.random.default_rng(1), sorted(set(yr))
        gap = {y: (P - R)[yr == y].mean() for y in ys}
        boot = [np.mean([gap[y] for y in rng.choice(ys, len(ys))]) for _ in range(2000)]
        rows.append({'when': label, 'pairs': len(R), 'priced': round(float(P.mean()), 1), 'turned_out': round(float(R.mean()), 1), 'gap_95': [round(float(np.percentile(boot, q)), 1) for q in (2.5, 97.5)],
                     'no_option': round(float(S.mean()), 1), 'apart': round(float(I.mean()), 1), 'rmse': round(mse(P) ** .5, 1), 'rmse_no_option': round(mse(S) ** .5, 1), 'rmse_apart': round(mse(I) ** .5, 1),
                     'rmse_average': round(mse(np.full(len(R), R.mean())) ** .5, 1)})
        x = rows[-1]
        rep.append(f"  {label:22} n={x['pairs']}: priced {x['priced']:6.1f}, turned out {x['turned_out']:6.1f} (95% of the gap {x['gap_95'][0]:+.1f} to {x['gap_95'][1]:+.1f}) | no option value {x['no_option']:6.1f}, "
                   f"slots drawn apart {x['apart']:6.1f} | RMSE {x['rmse']}, no option {x['rmse_no_option']}, apart {x['rmse_apart']}, one price for all {x['rmse_average']}")
        q = np.argsort(P, kind='stable')
        rep.append('      by fifth of price: ' + '; '.join(f'{P[i].mean():.0f} -> {R[i].mean():.0f}' for i in np.array_split(q, 5)))
    return rep, rows


def report():
    sys.modules.setdefault('swaps', sys.modules[__name__])
    import grade as G
    rep, rows = evaluate()
    rep.append('\nEvery right the ledger has: priced when it was first traded, and as it turned out (points over ten seasons, 5% a season)')
    tot, held_ = [], []
    for aid, a in sorted(G.A.items(), key=lambda x: (x[1].get('year') or 9999, x[0])):
        ev = G.EV.get(aid)
        if a.get('kind') != 'swap' or not ev:
            continue
        d = G.TR.get(ev[0][2].get('tx'), {}).get('agreed') or ev[0][0]
        y0 = G.season_of(d)
        at, to = G.expected_total(aid, None, d, y0)[0], G.horizon(G.held(aid, 0), y0)
        done = ev[-1][2]['to'] == 'RETIRED'
        if done:
            tot.append((at, to))
        used = 'took #%d for #%d' % tuple(a['took']) if a.get('took') else ('not used' if done else 'open')
        rep.append(f"  {a.get('year')} r{a.get('round')} {a['teams'][0]}>{a['teams'][1]}  {d}: {at:6.1f} then, {to:6.1f} {'now' if not done else 'as it turned out'}  {used}"
                   + ('  UNPRICED: terms not clear' if a.get('unpriced') or not a.get('year') else '') + ('  given back' if a.get('given_back') else ''))
        held_.append({'asset': aid, 'on': d, 'at_time': round(at, 2), 'turned_out': round(to, 2), 'state': used})
    x = np.array(tot)
    rep.append(f"\nRights whose draft has been held ({len(x)}): priced {x[:, 0].mean():.1f} a right on average, turned out {x[:, 1].mean():.1f}; used {sum(1 for r in x if r[1])} times")
    open(os.path.join(OUT, 'swaps_report.txt'), 'w').write('\n'.join(rep) + '\n')
    json.dump({'version': VERSION, 'pairs': rows, 'rights': held_}, open(os.path.join(OUT, 'swaps_report.json'), 'w'), indent=1)
    print('\n'.join(rep))


if __name__ == '__main__':
    report()
