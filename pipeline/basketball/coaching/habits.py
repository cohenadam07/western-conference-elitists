"""habits.py — five rotation and timeout habits, read from the published stints and decisions tables.

    python3 pipeline/basketball/coaching/habits.py [2025-26]      # the season's coaches, printed

They were picked from thirteen tried on Dec 22 2026 (BUILD-NOTES.md, "Habits"): these five repeat from one season to the
next and go with a coach to his next team. They are read from public/bcs/data, not from the saved bundles, so past
seasons get them without a rebuild on the Mac and anyone can recount them from the Data Room.

  fives_g      different five-man groups he used in a game (a five on the floor for no time is not one)
  q2_starters  how many of the game's starters are on the floor when the second quarter opens
  q4_starters  the same for the fourth
  run_answer   share of the opponent's 8-0 runs, or longer, that he called a timeout in
  late_swaps   lineup changes in the last three minutes of a fourth quarter while the margin is within 8

Regular season only, games whose stints cover the game (`stints_ok`); the runs need no stints.
"""
import gzip
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "..", "public", "bcs", "data")
KEYS = ("fives_g", "q2_starters", "q4_starters", "run_answer", "late_swaps")
FIRST = "2002-03"
RUN, CLOSE, LATE = 8, 8, 180.0


def table(folders, name, season):
    """The table's rows from the first folder that has the season: this build's own, then the published one."""
    path = next(p for p in (os.path.join(f, name, f"{season}.json.gz") for f in folders) if os.path.exists(p))
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    return [dict(zip(d["columns"], r)) for r in d["rows"]]


def team_stints(rows, side):
    """The stints table's rows of one game, as one_game reads them. side: 'home' or 'away'."""
    sign = 1 if side == "home" else -1
    return [(s["period"], s["start"], s["end"], s[side + "5"], sign * s["margin_home_start"]) for s in rows]


def one_game(stints, opens=(("q2_starters", 2), ("q4_starters", 4)), last=4):
    """One team's game -> {key: value}, only what the game had. `stints` in order: (period, start, end, the five, the
    team's margin when it came in). `opens`: the periods to count the starters at; `last`: the final regulation period.
    A five that was on for no time is two substitutions logged one after the other, not a lineup he used, and a stint
    that does not name five different men is skipped (32 of Charlotte's in 2004-05 until the Dec 22 2026 rebuild, B146)."""
    stints = [s for s in stints if s[1] > s[2] and len(set(s[3])) == 5]
    if not stints:
        return {}
    starters = set(stints[0][3])
    out = dict(fives_g=len({frozenset(s[3]) for s in stints}))
    for key, period in opens:
        first = next((s for s in stints if s[0] == period), None)
        if first:
            out[key] = len(starters & set(first[3]))
    final = [s for s in stints if s[0] == last]
    # a change counts by when the new five comes in, whenever the five it replaces came in
    if any(s[2] < LATE and abs(s[4]) <= CLOSE for s in final):
        out["late_swaps"] = sum(b[1] <= LATE and abs(b[4]) <= CLOSE and set(a[3]) != set(b[3]) for a, b in zip(final, final[1:]))
    return out


def season(folders, name):
    """{(team, coach): {key: (mean, n)}} for one season; run_answer in percent."""
    games = {(g["gid"], g["team"]): g for g in table(folders, "games", name) if g["type"] == "RS"}
    seen = defaultdict(lambda: defaultdict(list))
    by_game = defaultdict(list)
    for s in table(folders, "stints", name):
        by_game[s["gid"]].append(s)
    for gid, stints in by_game.items():
        stints.sort(key=lambda s: (s["period"], -s["start"]))
        for side in ("home", "away"):
            g = games.get((gid, stints[0][side]))
            if g and g["stints_ok"] and g["coach"]:
                for k, v in one_game(team_stints(stints, side)).items():
                    seen[(g["team"], g["coach"])][k].append(v)
    for r in table(folders, "decisions", name):
        g = games.get((r["gid"], r["team"]))
        if g and g["coach"] and r["kind"] == "run_against" and r["b"] >= RUN and r["c"] is not None:      # null: his timeouts are not logged (B280)
            seen[(g["team"], g["coach"])]["run_answer"].append(100.0 if r["c"] else 0.0)
    return {who: {k: (round(sum(xs) / len(xs), 4), len(xs)) for k, xs in ks.items()} for who, ks in seen.items()}


if __name__ == "__main__":
    for who, v in sorted(season([DATA], sys.argv[1] if len(sys.argv) > 1 else "2025-26").items()):
        print(*who, {k: v[k] for k in KEYS if k in v})
