"""python3 pipeline/college/test_full_games.py    lost games back and blowouts in full (full_games.py), by hand and on the published tables"""
import copy
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402
import full_games as F  # noqa: E402

PUBLIC = os.path.join(HERE, "..", "..", "public")


def games(*rows):
    return pd.DataFrame(rows, columns=["eid", "gid", "min", "ot", "margin"])


# credit, by hand. Three close games at 30 of 40 and a blowout at 20: his share is (3 x .75 + 5 x .6875) / 8 = .7109375 of the blowout,
# 28.4375 minutes, so 118.4375 for 110 played
k = F.credit(games(*[("a", str(g), 30, 0, 5) for g in range(3)], ("a", "9", 20, 0, -31)))
assert abs(k["a"] - 118.4375 / 110) < 1e-9, k
# hurt in the first minute of a blowout, no credit; nothing but close games, none; an overtime game is 45 minutes
k = F.credit(games(("hurt", "1", 30, 0, 2), ("hurt", "2", 1, 0, 30), ("close", "1", 30, 0, 14), ("close", "2", 10, 0, -14), ("ot", "1", 45, 1, 2), ("ot", "2", 40, 0, 15)))
assert k == {"hurt": 1.0, "close": 1.0, "ot": 1.0}, k
# who plays more once it is decided is brought down to his part in close ones, by the same rule
assert F.credit(games(*[("sub", str(g), 5, 0, 1) for g in range(20)], ("sub", "x", 30, 0, 40)))["sub"] < 1

# a table: lost game in, once, and a rebuild that has the game already leaves the man alone
doc = {"season": "x", "players": [["1"], ["2"], ["3"]], "samples": {"poss": [1, 1, 1], "poss_g": [100, 200, None]}}
rows = games(("1", "g1", 30, 0, 3), ("2", "g1", 30, 0, 3))
lost = {"1": {"g": [["g2", 30, 0, -3, 50]], "r": 0.4}}
assert F.apply_doc(copy.deepcopy(doc), rows, lost) == {"poss": [150, 200, None], "back": {"0": [1, 50, 0.4]}}
assert F.apply_doc(copy.deepcopy(doc), pd.concat([rows, games(("1", "g2", 30, 0, -3))]), lost) == {"poss": [100, 200, None], "back": {}}

# ESPN's box: a side whose men do not add up to the final is left to the team line, and its men get nothing
names = ["MIN", "PTS", "FG", "3PT", "FT", "REB", "AST", "TO", "STL", "BLK", "OREB", "DREB", "PF"]
man = lambda i, pts: {"athlete": {"id": i} if i else {}, "starter": True, "stats": ["40", str(pts), "5-10", "0-1", "0-0", "4", "1", "2", "0", "0", "1", "3", "2"]}  # noqa: E731
side = lambda t, *men: {"team": {"id": t}, "statistics": [{"names": names, "athletes": list(men)}]}  # noqa: E731
line = {"team": {"id": "8"}, "statistics": [{"name": "fieldGoalsMade-fieldGoalsAttempted", "displayValue": "25-60"}, {"name": "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "displayValue": "5-20"},
                                            {"name": "freeThrowsMade-freeThrowsAttempted", "displayValue": "10-12"}, {"name": "offensiveRebounds", "displayValue": "9"}, {"name": "turnovers", "displayValue": "11"}]}
got = F.box_sides({"home": 7, "home_pts": 30, "away_pts": 65}, {"players": [side("7", man("11", 20), man(None, 10)), side("8", man("21", 12))], "teams": [line]})
assert list(got["7"][0]) == ["11", "?1"] and got["7"][1]["fga"] == 20, got["7"]
assert got["8"][0] is None and (got["8"][1]["fga"], got["8"][1]["oreb"], got["8"][1]["tov"], got["8"][1]["pts"]) == (60, 9, 11, 65), got["8"]

# the published tables: what they hold is what the games on the site and the seed give, every season, and the men it was built for
known = {("2018-19", "Zion Williamson"): (33, 990), ("2018-19", "Cassius Winston"): (39, None)}
for s in C.SEASONS:
    doc, rows = F.read(os.path.join(PUBLIC, "cbb", "s", f"{s}.json.gz")), F.logs(PUBLIC, s)
    was = doc.get("full")
    assert was, f"{s}: no full-game possessions; run full_games.py fill public {s}"
    now = F.apply_doc(doc, rows)
    n = len(was["poss"])
    bad = [i for i in range(n) if (was["poss"][i] is None) != (now["poss"][i] is None) or (was["poss"][i] is not None and abs(was["poss"][i] - now["poss"][i]) > 0.01 * was["poss"][i] + 1)]
    assert n == len(doc["players"]) and len(bad) <= 0.02 * n, f"{s}: {len(bad)} of {n} men are not what their games give"
    assert was["back"] == now["back"], s
    base = sum(p for p in doc["samples"].get("poss_g") or doc["samples"]["poss"] if p) + sum(v[1] for v in was["back"].values())
    assert 0.98 < sum(p for p in was["poss"] if p) / base < 1.02, f"{s}: the whole country gains or loses possessions"
    for (y, name), (gp, mins) in known.items():
        if y == s:
            i = next(i for i, p in enumerate(doc["players"]) if p[1] == name)
            e = str(doc["players"][i][0])
            assert doc["players"][i][8] + was["back"].get(str(i), [0])[0] == gp, (name, doc["players"][i][8])
            if mins:
                assert doc["players"][i][10] + sum(g[1] for g in F.lost_games(s)[e]["g"]) == mins, name
print("full games: ok,", len(C.SEASONS), "seasons")
