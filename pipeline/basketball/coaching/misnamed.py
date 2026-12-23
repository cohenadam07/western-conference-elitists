"""misnamed.py: a man ESPN's play-by-play logs under a teammate's name (B471, Dec 2026).

In some games of the older feeds a man who played has a full line in the box score and not one play, while every play
he made carries the name and id of somebody else, who has no minutes in that box or isn't in it at all, and who may
never have played for the team:

    CHA v SAS, Nov 9 2005 (251109030)   "Jason Williams enters the game for Bruce Bowen." is Melvin Sanders
                                        (box: 4 minutes; the plays give "Williams", a Heat guard, 4.6)
    LAC v SAC, Jan 19 2004 (240119012)  "Rod Strickland", 19.7 minutes, not in the box, is Matt Barnes (box: 20)
    HOU, eleven games of 2002-03        "Terence Morris" is Moochie Norris

Read as logged, the minutes went to the wrong man. Where he never played for the team, that put him on its roster: nine
team-seasons of 2003-04 to 2005-06 had such a man, his previous season weighing in the team's talent.

`renamed(g)` gives the game with those plays under the right id. The box score settles it, never a list of names. Two men
of one team pair up when
  * one has no box minutes and no box line, and the plays name him for that team;
  * the other has box minutes and is in no play; and
  * with the plays read as the second man's, his minutes from the substitutions come out at the box's (within SLACK), or
    his points and rebounds are the box's exactly, at least MIN_COUNTS of them; and the team's men are closer to their
    box minutes than before.
Each man has to fit one other and no more. Two men with minutes sharing one name (Norris and Morris, HOU, Nov 27 2002)
can't be told apart and stay as logged, and so does a game whose box has no minutes.

This lives beside the coaching pages and not in espn_tables, whose rules the NBA Savant's past-season counts and RAPM
were made under (seed_rules.py): there the same games need a recount and a refit.
"""
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import espn_tables as T  # noqa: E402

SLACK = 1.5             # minutes: the box rounds each man to the minute, and a substitution can be logged late
MIN_COUNTS = 3          # points and rebounds that have to agree where the minutes don't
LINE = ("pts", "fga", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")


def _blank(b):
    return not b.get("min") and not any(b.get(k) for k in LINE)


def _as(g, x, y):
    """The game with every play of id x under id y."""
    return dict(g, plays=[dict(p, ath=[y if a == x else a for a in p["ath"]]) if x in (p.get("ath") or ()) else p
                          for p in g["plays"]])


def candidates(g):
    """[(team, id named in the plays with no box line, [ids with box minutes and no play])], before any reading."""
    box = {b["eid"]: b for b in g.get("players") or ()}
    alias = T.aliases(g)                      # a second id of a man in the box is his (B409): not this
    acts, side = Counter(), {}
    for p in g.get("plays") or ():
        sub = int(p.get("tid") or 0) == T.SUB_ID
        for i, a in enumerate(p.get("ath") or ()):
            if not a:
                continue
            a = alias.get(a, a)
            acts[a] += 1
            if sub and i < 2 and p.get("team"):
                side.setdefault(a, p["team"])
    silent = defaultdict(list)
    for b in box.values():
        if (b.get("min") or 0) > 0 and not acts[b["eid"]]:
            silent[b["team"]].append(b["eid"])
    out = []
    for a, t in side.items():
        b = box.get(a)
        if silent.get(t) and (b is None or (b["team"] == t and _blank(b))):
            out.append((t, a, silent[t]))
    return out


def _off(parsed, g, team):
    return sum(abs((parsed["seconds"].get(b["eid"], 0) or 0) / 60 - (b.get("min") or 0)) for b in g["players"] if b["team"] == team)


def _fits(g, parsed, box, y, team, before):
    """The plays read as y's agree with y's box line."""
    if _off(parsed, g, team) >= before:
        return False
    if abs((parsed["seconds"].get(y, 0) or 0) / 60 - box[y]["min"]) <= SLACK:
        return True
    got = Counter()
    for s in parsed["stints"]:
        for k, v in (s.box.get(y) or {}).items():
            got[k] += v
    pts, reb = int(box[y].get("pts") or 0), int((box[y].get("oreb") or 0) + (box[y].get("dreb") or 0))
    return got["pts"] == pts and got["oreb"] + got["dreb"] == reb and pts + reb >= MIN_COUNTS


def pairs(g):
    """{id in the plays: the id of the man who made them}; empty for nearly every game, at the cost of one pass."""
    cand = candidates(g)
    if not cand:
        return {}
    g = T.without_repeats(g)
    box = {b["eid"]: b for b in g["players"]}
    base = T.parse_game(g)
    before = {t: _off(base, g, t) for t, _, _ in cand}
    fit = [(x, y) for t, x, ys in cand for y in ys if _fits(g, T.parse_game(_as(g, x, y)), box, y, t, before[t])]
    nx, ny = Counter(x for x, _ in fit), Counter(y for _, y in fit)
    return {x: y for x, y in fit if nx[x] == 1 and ny[y] == 1}


def renamed(g):
    """The game with each misnamed man's plays under his own id; the same object where there is none."""
    for x, y in pairs(g).items():
        g = _as(g, x, y)
    return g
