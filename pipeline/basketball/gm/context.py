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


def summer(day):
    """The season (end year) a signing was for: from July 1 on, the next one."""
    return int(day[:4]) + (day[5:7] >= '07')


class Context:
    def __init__(self, decisions):
        self.n = collections.Counter()
        self.teams = set(M['worth'])
        for d in decisions:
            if d['type'] == 'signing' and (d.get('at_time') or 0) >= STAR:
                self.n[(d['team'], summer(d['agreed']))] += 1

    def of(self, team, start, active):
        tv = M['tv_homes']
        out = {'market_rank': place(tv, team), 'market_of': len(tv), 'tv_homes': tv.get(team), 'as_of': M['as_of']}
        if active:
            out.update(worth=M['worth'].get(team), worth_rank=place(M['worth'], team))
        y1 = summer(start)
        y0 = max(FIRST, y1 - YEARS)
        if y1 - y0 >= LEAST and team in self.teams:
            c = {t: sum(self.n[(t, y)] for y in range(y0, y1)) for t in self.teams}
            out.update(stars_before=c[team], stars_average=round(sum(c.values()) / len(c), 1), stars_from=y0, stars_to=y1 - 1)
        return out
