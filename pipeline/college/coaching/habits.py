"""habits.py — three rotation habits, counted from a season's own stints table with NBA Coaching Savant's code
(pipeline/basketball/coaching/habits.py: read its docstring).

  fives_g      different five-man groups he used in a game (a five on the floor for no time is not one)
  h2_starters  how many of the game's starters are on the floor when the second half opens
  late_swaps   lineup changes in the last three minutes of the second half while the margin is within 8

Kept because they repeat and move with the coach: season percentiles over 2023-24 to 2025-26, as the page's own board
measures them (cbcs/board.json, travels). The last row is the check that it is the coach and not the school:

                                    fives_g   h2_starters   late_swaps
  same coach, same school (~511)      .60         .27           .44
  same coach, new school (~41)        .60         .44           .33
  same school, new coach (107)        .22         .08          -.03

They need the lineup games, so they start in 2023-24. The table has no running score: the margin when a five comes in is
the points of the stints before it, which add up to the final margin in 95% of 2023-24's team-games, 98% of 2024-25's and all but 4 of 2025-26's.
College Savant's stints hold the regular season and the postseason, and so do these, as every rotation stat here does.
"""
import importlib.util
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("nba_habits", os.path.join(HERE, "..", "..", "basketball", "coaching", "habits.py"))
NBA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(NBA)
KEYS = ("fives_g", "h2_starters", "late_swaps")


def team_stints(rows):
    """One team's stints in a game, from the table's rows in their own order, as the NBA's one_game reads them."""
    out, margin = [], 0.0
    for s in rows:
        out.append((s["period"], s["start"], s["end"], s["five"], margin))
        margin += s["pts"] - s["opp_pts"]
    return out


def season(table):
    """{(team, coach): {key: [mean, games]}} from a stints table (dict of cols and rows)."""
    games = defaultdict(list)
    for r in table["rows"]:
        s = dict(zip(table["cols"], r))
        if s["coach"]:
            games[(s["gid"], s["team"], s["coach"])].append(s)
    seen = defaultdict(lambda: defaultdict(list))
    for (_, team, coach), rows in games.items():
        for k, v in NBA.one_game(team_stints(rows), opens=(("h2_starters", 2),), last=2).items():
            seen[(team, coach)][k].append(v)
    return {who: {k: [round(sum(xs) / len(xs), 4), len(xs)] for k, xs in ks.items()} for who, ks in seen.items()}


def add(B):
    """Put the season's habits among its coaches' values, in place. True if any value changed: the season needs ranking
    again (the bundles stored before 1.2.0 have none)."""
    table = B["data"].get("stints")
    changed = False
    for who, vals in (season(table) if table else {}).items():
        c = B["cts"].get(who)
        for k, v in vals.items() if c else ():
            if c["values"].get(k) != v:
                c["values"][k], changed = v, True
    return changed
