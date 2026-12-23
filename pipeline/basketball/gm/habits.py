"""habits.py: how a GM goes about the job, and how today's roster was put together. Two descriptions, neither a grade.

Habits: how often he did each thing, a season in charge, set against what the league did in those same seasons.
    a count is credited like a grade (gm_credit: the share of the call that was his)
    a season counts by his share of the team's games; only finished seasons count
    league rate of a season = everyone's credited count that season / everyone's shares of it
    his norm = the league rates of his own seasons, weighted by his share of each
    percentile = where (his rate - his norm) falls among every spell with two or more seasons' worth of finished
    seasons in charge. It says how much, never how well.
How built: each player on the books today by how the team got him (drafted, traded for, signed), in the value the page
already lists; picks still to be used apart.
"""
import bisect, collections, datetime as dt

KINDS = [('trades', 'Trades'), ('firsts_out', 'First-round picks traded away'), ('firsts_in', 'First-round picks traded for'),
         ('signings', 'Signings, waivers and releases'), ('kept', 'Own players re-signed or extended'), ('let_go', 'Players let go in free agency')]
TYPE = {'trade': 'trades', 'sign-and-trade': 'trades', 'signing': 'signings', 'waiver': 'signings', 'release': 'signings', 'waiver claim': 'signings',
        're-signing': 'kept', 'extension': 'kept', 'left in free agency': 'let_go'}
MIN_SHARE = 2.0          # finished seasons in charge, by his share, to have a percentile
HOW = {'drafted': 'drafted', 'conveyed': 'drafted', 'trade': 'trade', 'sale': 'trade', 'swap exercised': 'trade',
       'sign': 'signed', 're-sign': 'signed', 'claim': 'signed'}      # the rest (on the roster when the record opens, expansion drafts): 'other'
DRAFT_WINDOW = 30        # days after the draft: a rookie traded for in them was drafted for the team


def counts(d, assets):
    """{habit: how many} in one decision."""
    out = collections.Counter()
    if d.get('first_deal'):                  # signing his own draft pick keeps nobody (B481)
        return out
    if TYPE.get(d['type']):
        out[TYPE[d['type']]] += 1
    if TYPE.get(d['type']) == 'trades':
        first = lambda a: a.startswith('pick:') and (assets.get(a) or {}).get('round') == 1
        out['firsts_out'] += sum(map(first, d.get('out') or []))
        out['firsts_in'] += sum(map(first, d.get('in') or []))
    return out


def habits(spells):
    """spells: {key: {'shares': {season: share}, 'counts': {season: {habit: n}}}}, finished seasons only.
    -> {key: {habit: {'rate', 'league', 'pct', 'n'}}}, for spells of MIN_SHARE or more; and how many those are."""
    pool = sorted(k for k, s in spells.items() if sum(s['shares'].values()) >= MIN_SHARE)
    out = {k: {} for k in pool}
    for h, _ in KINDS:
        did, seasons = collections.Counter(), collections.Counter()
        for s in spells.values():
            for y, w in s['shares'].items():
                did[y] += s['counts'].get(y, {}).get(h, 0)
                seasons[y] += w
        league = {y: did[y] / seasons[y] for y in seasons if seasons[y]}
        gap = {}
        for k in pool:
            s = spells[k]
            w = sum(s['shares'].values())
            n = sum(s['counts'].get(y, {}).get(h, 0) for y in s['shares'])
            norm = sum(v * league[y] for y, v in s['shares'].items()) / w
            out[k][h] = {'rate': round(n / w, 2), 'league': round(norm, 2), 'n': round(n, 1)}
            gap[k] = round(n / w - norm, 6)
        xs = sorted(gap.values())
        for k in pool:
            out[k][h]['pct'] = round(100 * bisect.bisect_left(xs, gap[k]) / max(1, len(xs) - 1))
    return out, len(pool)


def arrivals(events, assets):
    """{player: [(date, team, how)]}, how = drafted, trade, signed or other, each time a team that did not have him got him."""
    day = dt.date.fromisoformat
    drafted, out = {}, collections.defaultdict(list)
    for e in sorted(events, key=lambda e: (e['date'], e['kind'] != 'drafted')):
        a = e['asset']
        if not a.startswith('player:'):
            continue
        if e['kind'] == 'drafted':
            drafted[a] = e['date']
        if e['from'] == e['to']:
            continue
        how = HOW.get(e['kind'], 'other') if len(e['to']) == 3 else 'left'
        if how == 'trade' and a in drafted and 0 <= (day(e['date']) - day(drafted[a])).days <= DRAFT_WINDOW:
            how = 'drafted'
        prev = out[a][-1] if out[a] else None
        if e['kind'] == 're-sign' and prev and prev[1] == e['to']:
            continue                                          # his own free agent back: he came in when he first did
        out[a].append((e['date'], e['to'], how))
    return out


def arrival(arr, asset, team, day):
    """(how, date) the team got a player it holds on a day; None if the ledger does not say."""
    got = [x for x in arr.get(asset, []) if x[0] <= day]
    return (got[-1][2], got[-1][0]) if got and got[-1][1] == team else None
