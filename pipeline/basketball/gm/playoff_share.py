"""playoff_share.py: how much of a season's worth a player brought to his team's playoff run (Adam, Dec 24, 2026: the OG Anunoby trade "directly
led to winning a championship").

A title is won in the playoffs, so what a move did for a played season's title is counted at the minutes its men played in that run, not at
their regular season: OG Anunoby played 17 of New York's 19 playoff games in 2026 and Immanuel Quickley none of Toronto's 7. For a man on a
playoff team this is

    (his playoff minutes for each playoff game of his team) / (his regular-season minutes, for any team, for each game of the season)

by which his whole season's points are multiplied (rate as in the season: the Value tab's test found a point worth about the same in both).
A man whose team missed the playoffs is given the usual share for his minutes a game (below): starters play more in the playoffs, the end of
the bench less than half. From 2002-03, where every playoff rotation is on file (NBA Coaching
Savant's, public/bcs/data/rotation); before that the regular season stands.

    python3 playoff_share.py       # -> out/playoff_share.json: {season's end year: {NBA id: [share, 1 if his team made the playoffs]}}
"""
import collections, functools, glob, gzip, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
ROT = os.path.join(HERE, '..', '..', '..', 'public', 'bcs', 'data', 'rotation')
LEAST = 200                    # regular-season minutes, below which a share says nothing
STEP = 4                       # minutes a game, in the groups the usual share is read by


def season(path):
    """{NBA id: (his team made it, playoff minutes a team game, regular-season minutes a team game, minutes a game he played)}."""
    d = json.load(gzip.open(path))
    ix = {c: i for i, c in enumerate(d['columns'])}
    playoff, regular = collections.Counter(), collections.Counter()
    games, played, last = collections.defaultdict(set), collections.defaultdict(set), {}
    for r in d['rows']:
        kind, t, p, g = (r[ix[c]] for c in ('kind', 'team', 'pid', 'gid'))
        m = sum(b - a for a, b in r[ix['intervals']]) / 60
        if kind == 'PO':
            playoff[(t, p)] += m
        elif kind == 'RS':
            regular[p] += m
            played[p].add(g)
            last[p] = max(last.get(p, ('', '')), (r[ix['date']], t))         # the team he ended the regular season with
        games[(kind, t)].add(g)
    out = {}
    for p, (_, t) in last.items():
        if regular[p] >= LEAST:
            n = len(games[('PO', t)])
            out[str(p)] = (bool(n), playoff[(t, p)] / n if n else 0.0, regular[p] / len(games[('RS', t)]), regular[p] / len(played[p]))
    return out


def build():
    S = {str(int(os.path.basename(f)[:4]) + 1): season(f) for f in sorted(glob.glob(os.path.join(ROT, '*.json.gz')))}
    S = {y: s for y, s in S.items() if any(x[0] for x in s.values())}         # a season with no playoffs on file yet has none
    a, b = collections.Counter(), collections.Counter()
    top = 36 // STEP
    for s in S.values():
        for made, po, rs, per in s.values():
            if made:
                k = min(int(per // STEP), top)
                a[k] += po
                b[k] += rs
    usual = {k: a[k] / b[k] for k in b}
    return {y: {p: [round(po / rs if made else usual[min(int(per // STEP), top)], 3), int(made)] for p, (made, po, rs, per) in s.items()} for y, s in S.items()}, usual


@functools.lru_cache(None)
def table():
    return json.load(open(os.path.join(OUT, 'playoff_share.json')))


def share(pid, y):
    """What his season's points are multiplied by for its title, None where there is nothing to read (before 2002-03, or hardly played)."""
    return table().get(str(y), {}).get(str(pid), (None,))[0]


if __name__ == '__main__':
    P, usual = build()
    json.dump(P, open(os.path.join(OUT, 'playoff_share.json'), 'w'), sort_keys=True)
    print(len(P), 'seasons', min(P), 'to', max(P), '| usual share by minutes a game', {k * STEP: round(v, 2) for k, v in sorted(usual.items())})
