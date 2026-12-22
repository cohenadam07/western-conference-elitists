"""context.py — what a GM had to work with besides the roster: the market, the team's worth, and whether stars had been signing there.

Shown beside his numbers, never inside them. Tested Dec 22, 2026 (30 franchises, 1996-97 on): bigger markets and richer teams did sign
more of other teams' top free agents (r 0.45 [0.12, 0.67] and 0.50), but a team's own record of it says little about its next three to
ten years (r 0.02 to 0.15), so a GM who signs stars where nobody had before is not simply riding the past, and the card says which it was."""
import collections, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
M = json.load(open(os.path.join(HERE, 'markets.json')))
STAR = 300              # points projected on the day: about the 200 best signings away from other teams since 1996
FIRST, YEARS, LEAST = 1997, 10, 5


def place(d, t):
    return 1 + sum(v > d[t] for v in d.values()) if t in d else None


class Context:
    def __init__(self, decisions):
        self.n = collections.defaultdict(list)          # {team: the day each star signed}
        self.teams = set(M['worth'])
        for d in decisions:
            if d['type'] == 'signing' and (d.get('at_time') or 0) >= STAR:
                self.n[d['team']].append(d['agreed'])

    def of(self, team, start, active):
        tv = M['tv_homes']
        out = {'market_rank': place(tv, team), 'market_of': len(tv), 'tv_homes': tv.get(team), 'as_of': M['as_of']}
        if active:
            out.update(worth=M['worth'].get(team), worth_rank=place(M['worth'], team))
        # the ten years to the day before the job began (until Dec 22, 2026 the season he was hired in was left out, last summer's signings with it)
        y1 = int(start[:4])
        since = max(f'{FIRST - 1}-07-01', f'{y1 - YEARS}{start[4:]}')
        if start >= f'{FIRST - 1 + LEAST}-07-01' and team in self.teams:
            c = {t: sum(since <= day < start for day in self.n[t]) for t in self.teams}
            out.update(stars_before=c[team], stars_average=round(sum(c.values()) / len(c), 1), stars_from=int(since[:4]) + 1, stars_to=y1)
        return out
