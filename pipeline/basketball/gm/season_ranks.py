"""
season_ranks.py — each season, where a front office's value created ranked among the league's teams.

  value created   the season's share of GM Value Added, counted as it stood then: what the team did on the floor above an
                  average team (margin with 30% of opponents' shooting luck taken out, in points: gm5.ADJ), plus the change
                  in what its players and picks were projected to be worth from one July 1 to the next (the portfolio on
                  the card: ten seasons ahead, 5% a year, by the chance the team still controls each), less the payroll above the
                  league's average (payroll.py, from 2005-06; a team below it is credited): the season's own without what was owed
                  for it on the July 1 before, and what was added to the seasons after it
  a season        July 1 to June 30, so a June draft counts for the season it closes and July's signings for the next.
                  The season under way runs from July 1 to today, its margin counted for the share of the schedule played (B476)
  the pool        every team that season (22 in 1979-80, 30 from 2004-05). The team's number is ranked: a front office
                  that ran part of a season carries the share of its games

The parts add up across a tenure: floor + (last books - first books) - payroll, the sum GM Value Added at the time makes.

    rows = build(books, floor, now, today, finished, payroll)      # books {(team, day): value}, floor and payroll {(team, season): points}
"""


def edges(y, now, today, finished):
    """The two days a season's books are read: (July 1 before it, July 1 after it, or today while it is under way)."""
    return f'{y - 1}-07-01', f'{y}-07-01' if y != now or finished(y) else today


def places(vals):
    """{team: place}, the highest first; a tie shares the better place."""
    xs = sorted(vals.values(), reverse=True)
    return {t: xs.index(v) + 1 for t, v in vals.items()}


def build(books, floor, now, today, finished, payroll=None):
    """{(team, season): row}. A team whose books are missing on either day stops the build: a rank out of fewer teams
    than played would be wrong for all of them."""
    by = {}
    for (t, y), f in floor.items():
        by.setdefault(y, {})[t] = f
    out = {}
    for y, fl in by.items():
        a, b = edges(y, now, today, finished)
        gone = [t for t in fl if (t, a) not in books or (t, b) not in books]
        if gone:
            raise SystemExit(f'season ranks: no books for {sorted(gone)} in {y} ({a}, {b})')
        fl = {t: round(v, 1) for t, v in fl.items()}
        ch = {t: round(books[(t, b)] - books[(t, a)], 1) for t in fl}
        pay = {t: round((payroll or {}).get((t, y), 0.0), 1) + 0.0 for t in fl}
        tot = {t: round(fl[t] + ch[t] - pay[t], 1) for t in fl}
        R, F, C = places(tot), places(fl), places(ch)
        for t in fl:
            out[(t, y)] = {'season': y, 'rank': R[t], 'of': len(fl), 'value': tot[t], 'floor': fl[t], 'floor_rank': F[t], 'books': ch[t], 'books_rank': C[t], 'payroll': pay[t],
                           'opened': round(books[(t, a)], 1), 'closed': round(books[(t, b)], 1), 'so_far': b == today and not finished(y)}
    return out


def card(rows, team, seasons):
    """A tenure's rows: seasons = [(season, his share of its games, games)]."""
    return [dict(rows[(team, y)], share=round(sh, 3)) for y, sh, *_ in seasons if (team, y) in rows]
