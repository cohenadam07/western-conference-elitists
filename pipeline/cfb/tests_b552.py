"""College football: men ESPN left off a play, two-point tries, wrong roster positions, ranks and records (B552 to B557, B561, B567).

    python3 pipeline/cfb/tests_b552.py

Every play below is made up, written the way ESPN writes them, unless a line says it is real.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["CFB_HOME"] = tempfile.mkdtemp(prefix="cfb-tests-")
sys.path[0] = str(Path(__file__).resolve().parents[2])      # not this folder: its numbers.py would hide Python's own

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pipeline.cfb import plays as P  # noqa: E402

FLAGS = ["f_rush", "f_pass", "f_comp", "f_att", "f_sack", "f_int", "f_fum", "f_fum_lost", "f_kneel", "f_pen_noplay"]
MEN = ["passer", "rusher", "receiver"]


def frame(rows):
    out = []
    for i, r in enumerate(dict(r) for r in rows):
        x = dict(game_id=1, play_id=i + 1, season=2023, week=1, season_type=2, period=1, half=1, off=10.0, deff=20.0,
                 down=3.0, dist=8.0, ytg=50.0, secs_half=float(1800 - 20 * i), ptype="Rush", text="", yards=0)
        x.update({f: False for f in FLAGS}, **{m: np.nan for m in MEN})
        for f in r.pop("flags", ()):
            x["f_" + f] = True
        x.update(r)
        out.append(x)
    return pd.DataFrame(out)


def miss(passer=np.nan, text="pass incomplete to C Three", **k):
    return dict(ptype="Pass Incompletion", flags=("pass", "att"), text=text, passer=passer, **k)


def run(rusher=np.nan, text="run for 4 yds to the HOM 40", **k):
    return dict(ptype="Rush", yards=4, flags=("rush",), text=text, rusher=rusher, **k)


def box(throws=(), runs=()):
    """The player box: (id, name, attempts) of team 10."""
    rows = [dict(category="passing", athlete_id=i, athlete_name=n, team_id=10, game_id=1, **{"completions/passingAttempts": f"0/{a}"}) for i, n, a in throws]
    rows += [dict(category="rushing", athlete_id=i, athlete_name=n, team_id=10, game_id=1, rushingAttempts=a) for i, n, a in runs]
    return pd.DataFrame(rows)


class Names(unittest.TestCase):
    def ids(self, rows, pb, col="passer"):
        return [None if np.isnan(v) else int(v) for v in P.finish(frame(rows), None, pb)[col]]

    def test_the_only_man_who_threw_gets_the_throws_with_no_name(self):
        self.assertEqual(self.ids([miss(7), miss(), miss(-7026)], box([(7, "Josh Hoover", 3)])), [7, 7, 7])

    def test_a_throw_or_two_over_the_box_is_still_his_and_three_are_not(self):
        self.assertEqual(self.ids([miss(7)] + [miss()] * 3, box([(7, "Josh Hoover", 2)])), [7, 7, 7, 7])
        self.assertEqual(self.ids([miss(7)] + [miss()] * 4, box([(7, "Josh Hoover", 2)])), [7, None, None, None, None])

    def test_of_two_men_the_one_who_is_short(self):
        self.assertEqual(self.ids([miss(7), miss(8), miss()], box([(7, "A One", 2), (8, "B Two", 1)])), [7, 8, 7])

    def test_two_men_short_and_nobody_can_say(self):
        self.assertEqual(self.ids([miss(7), miss(8), miss()], box([(7, "A One", 2), (8, "B Two", 2)])), [7, 8, None])

    def test_a_team_play_stays_the_teams(self):
        self.assertEqual(self.ids([miss(7), miss(-5, "TEAM pass incomplete")], box([(7, "A One", 5)])), [7, None])

    def test_the_text_names_another_man(self):
        sack = dict(ptype="Sack", yards=-7, flags=("pass", "sack"), text="Evan Crenshaw sacked by A Terrell for a loss of 7 yards")
        self.assertEqual(self.ids([miss(7), sack], box([(7, "Goose Crowder", 3)])), [7, None])

    def test_initial_and_surname_are_his(self):
        t = "(05:01) No Huddle-Shotgun #7 M.McIvor pass incomplete short left"
        self.assertEqual(self.ids([miss(7), miss(text=t)], box([(7, "Maverick McIvor", 2)])), [7, 7])

    def test_the_text_spells_him_another_way(self):
        men = [(7, "Jeff Van Camp", 9), (8, "David Kooi", 9)]
        for t in ("Jeff Vancamp pass incomplete.", "Jeff Vancamp deep in pass complete to Bo Ray", "J. Van Camp pass incomplete", "Jeff Van Camp sacked by Bo Ray"):
            self.assertEqual(self.ids([miss(text=t)], box(men)), [7], t)
        self.assertEqual(self.ids([miss(text="Cameron Higins flag pass incomplete to Bo Ray")], box([(7, "Cameron Higgins", 9), (8, "David Kooi", 9)])), [7])
        self.assertEqual(self.ids([miss(text="Raymond Maples post pass incomplete")], box([(7, "Raymond Johnson Maples", 9), (8, "David Kooi", 9)])), [7])

    def test_two_men_who_could_be_meant_are_nobody(self):
        self.assertEqual(self.ids([miss(text="J. Smith pass incomplete")], box([(7, "John Smith", 9), (8, "Jake Smith", 9)])), [None])

    def test_a_touchdown_text_starts_with_the_catch(self):
        t = "Bru McCoy 32 Yd pass from Hendon Hooker (Chase McGrath Kick)"
        self.assertEqual(self.ids([miss(text=t)], box([(7, "Hendon Hooker", 9), (8, "Bru McCoy", 9)])), [7])

    def test_team_is_the_team_in_small_letters_too(self):
        self.assertEqual(self.ids([miss(text="Team pass incomplete.")], box([(7, "Hendon Hooker", 1)])), [None])

    def test_a_box_score_with_nobody_in_it_asks_the_teams_other_games(self):
        d = P.finish(frame([miss(text="Bo Ray pass incomplete")]), None, pd.concat([box([(8, "David Kooi", 9)]), box([(7, "Bo Ray", 9)]).assign(game_id=2)]))
        self.assertEqual([None if pd.isna(x) else int(x) for x in d.passer], [7])

    def test_a_run_goes_to_the_man_the_text_names(self):
        rows = [run(3), run(text="Aaron Young run for 6 yds to the ODU 40"), run(text="D Four run for 2 yds to the ODU 42")]
        self.assertEqual(self.ids(rows, box(runs=[(3, "D Four", 9), (4, "Aaron Young", 9)]), "rusher"), [3, 4, 3])

    def test_a_sack_counts_as_the_quarterbacks_run_as_in_the_box(self):
        sack = dict(ptype="Sack", yards=-7, flags=("pass", "sack"), text="A One sacked for a loss of 7 yards", passer=7)
        rows = [sack, run(3), run()]
        self.assertEqual(self.ids(rows, box([(7, "A One", 1)], [(7, "A One", 1), (3, "D Four", 2)]), "rusher"), [None, 3, 3])

    def test_a_name_espn_gives_is_never_changed(self):
        self.assertEqual(self.ids([miss(9), miss(9)], box([(7, "A One", 9)])), [9, 9])

    def test_the_gate_stops_a_season_with_the_names_gone(self):
        d = P.finish(frame([miss()] * 40), None, None)
        with self.assertRaises(SystemExit):
            P.check_names(d, box([(7, "A One", 40)]), 2023)


class Tries(unittest.TestCase):
    TRY = dict(ptype="Pass Reception", yards=-62, down=1.0, dist=10.0, ytg=3.0, flags=("pass", "att", "comp"), text="A One pass complete to C Three")

    def test_first_and_ten_at_the_three_is_a_try(self):
        self.assertEqual(P.finish(frame([self.TRY])).cat[0], "skip")

    def test_first_and_goal_at_the_three_is_a_play(self):
        self.assertEqual(P.finish(frame([dict(self.TRY, dist=3.0, yards=3)])).cat[0], "pass")

    def test_the_gate(self):
        d = P.finish(frame([self.TRY]))
        P.check_tries(d, 2023)
        with self.assertRaises(SystemExit):
            P.check_tries(d.assign(cat="pass"), 2023)


class Ranks(unittest.TestCase):
    def test_the_career_tab_ranks_the_men_the_card_ranks(self):
        from pipeline.cfb.build import career_ranks
        value = pd.DataFrame(dict(pid=[1, 2, 3], slot="RB", value=[9.0, 8.0, 7.0], qualified=True))
        r, n = career_ranks(value, pd.DataFrame(dict(pid=[1, 2, 3], qual=[True, False, True])))
        self.assertEqual((r.to_dict(), int(n["RB"])), ({1: 1.0, 3: 2.0}, 2))


class AllSavant(unittest.TestCase):
    def test_the_teams_come_from_the_men_the_card_ranks(self):
        from unittest import mock
        from pipeline.cfb import numbers as N
        pl = pd.DataFrame(dict(pid=[1, 2, 3], name=list("abc"), cls_y=None, fr=False))
        value = pd.DataFrame(dict(pid=[1, 2, 3], slot="RB", value=[9.0, 8.0, 7.0], qualified=True, ret_value=0.0))
        fbs = pd.DataFrame(dict(school=["X"], conference=["Y"]), index=[10])
        ol = pd.DataFrame(dict(team=[10], value=[1.0], pass_pro_pts=[0.0], run_block_pts=[0.0], games=[1]))
        D = dict(season=2023, players=pl, value=value, team=np.array([10, 10, 10]), fbs=fbs, qual=np.array([False, True, True]),
                 effects={"": mock.Mock(tg=None)})
        with mock.patch.object(N, "ol_units", return_value=ol):
            A = N.all_savant(D)
        self.assertEqual([r["pid"] for r in A["heisman"]], [2, 3])
        self.assertNotIn(1, [r["pid"] for r in A["national"]])

    def test_the_gate_stops_an_unranked_pick(self):
        from pipeline.cfb.site import picks_ranked
        man = lambda i: dict(pid=i, name=f"man {i}")
        doc = dict(season=2023, national={"1": [man(1), dict(pid=None, name=None)]}, conference={"Y": [man(2)]}, freshman=[], heisman=[man(1)], non_qb=[])
        picks_ranked(doc, {1, 2})
        with self.assertRaises(SystemExit):
            picks_ranked(doc, {1})


class Records(unittest.TestCase):
    def games(self, y, rows):
        g = pd.DataFrame([dict(game_id=i, season=y, season_type=2, home=h, away=a, home_conf="X", away_conf="X", fbs_game=True, final=True, home_margin=7.0,
                               home_pts=27.0, away_pts=20.0, date=pd.Timestamp(d, tz="UTC"), notes=n, conference_game=cg, conference_competition=cc)
                          for i, (d, h, a, cg, cc, n) in enumerate(rows)])
        return g

    def conf(self, g):
        from pipeline.cfb.site import records
        r = records(g, pd.DataFrame(index=[1, 2, 3, 4]))
        return {t: (v["w"], v["l"], v["cw"], v["cl"]) for t, v in r.items()}

    def test_a_title_game_counts_in_the_record_and_not_in_the_conference(self):
        reg = [("2024-10-05 17:00", 1, 3, True, True, None), ("2024-10-05 17:00", 2, 4, True, True, None)]
        for y, title in ((2024, ("2024-12-07 21:00", 1, 2, True, True, "SEC Championship")), (2025, ("2025-12-06 21:00", 1, 2, False, False, "SEC Championship")),
                         (2018, ("2018-12-01 21:00", 1, 2, True, False, None))):
            got = self.conf(self.games(y, reg + [title]))
            self.assertEqual((got[1], got[2]), ((2, 0, 1, 0), (1, 1, 1, 0)), y)

    def test_before_2014_the_title_game_is_the_one_game_more(self):
        reg = [("2012-10-06 17:00", 1, 3, True, False, None), ("2012-10-06 17:00", 2, 4, True, False, None), ("2012-10-13 17:00", 4, 1, True, False, None),
               ("2012-10-13 17:00", 3, 2, True, False, None)]
        got = self.conf(self.games(2012, reg + [("2012-12-01 21:00", 1, 2, True, False, None)]))
        self.assertEqual((got[1], got[2]), ((2, 1, 1, 1), (1, 2, 1, 1)))

    def test_a_december_conference_game_is_not_a_title_game(self):
        got = self.conf(self.games(2020, [("2020-12-05 17:00", 1, 2, True, True, None)]))
        self.assertEqual(got[1], (1, 0, 1, 0))

    def test_a_game_between_two_leagues_is_no_conference_game(self):
        # Oregon's 2009: Purdue, Utah and Ohio State all carry ESPN's conference flag
        g = self.games(2009, [("2009-10-03 17:00", 1, 3, True, False, None), ("2009-09-12 17:00", 1, 2, True, False, None)])
        g.loc[1, "away_conf"] = "Y"
        self.assertEqual(self.conf(g)[1], (2, 0, 1, 0))

    def test_a_game_listed_twice_is_one_game(self):
        # real: Alabama 32, Georgia 28, Dec 1 2012, under 323360061 and 400434780
        g = pd.DataFrame(dict(game_id=[400434780, 323360061, 5], season=2012, date=pd.Timestamp("2012-12-01 21:00", tz="UTC"), home=[61, 61, 7], away=[333, 333, 8],
                              home_pts=[28.0, 28.0, 1.0], away_pts=[32.0, 32.0, 0.0], final=True))
        self.assertEqual(sorted(P.once(g).game_id), [5, 323360061])

    def test_two_games_still_to_play_are_left_alone(self):
        g = pd.DataFrame(dict(game_id=[1, 2], season=2026, date=pd.Timestamp("2026-12-05", tz="UTC"), home=-1, away=-1, home_pts=np.nan, away_pts=np.nan, final=False))
        self.assertEqual(len(P.once(g)), 2)


class Positions(unittest.TestCase):
    def test_a_quarterback_listed_as_an_end_is_a_quarterback(self):
        # Tommy Armstrong Jr., Nebraska 2014: listed DE, 329 dropbacks
        from pipeline.cfb import numbers as N
        e = lambda *c: pd.DataFrame({k: pd.Series(dtype=float) for k in ("pid",) + c})  # noqa: E731
        F = dict(dfn=pd.DataFrame(dict(pid=[5], dplays=[300.0], e_sack=1.0, e_stop=5.0, e_pbu=0.0, e_tkl=20.0, int=[0.0])),
                 qb=pd.DataFrame(dict(pid=[1, 5], db=[329.0, 30.0])), rush=pd.DataFrame(dict(pid=[1, 2, 4], rush=[114.0, 5.0, 60.0])),
                 rec=e("tgt_eff"), kick=e("fga"), punt=e("punts"))
        # 6: Jabrill Peppers, Michigan 2016: listed LB, 27 carries, credited on defence. 7: a fullback with 60 targets
        F["rush"] = pd.concat([F["rush"], pd.DataFrame(dict(pid=[6], rush=[27.0]))])
        F["rec"] = pd.DataFrame(dict(pid=[7], tgt_eff=[60.0]))
        ppl = pd.DataFrame(dict(pid=[1, 2, 4, 5, 6, 7], pos=["DE", "LB", "OL", "DE", "LB", "FB"], weight=220.0, height=74.0))
        m = dict(intercept=0.0, feats=[], mu=[], sd=[], coef=[], fill={})
        s = N.positions(2014, F, ppl, {"positions": {"DL?": m, "DB?": m}}, defended={6}).set_index("pid")
        self.assertEqual(s.slot.to_dict(), {1: "QB", 2: N.BASE["LB"], 4: "RB", 5: N.BASE["DE"], 6: N.BASE["LB"], 7: N.BASE["FB"]})     # 5 carries change nobody; a real end stays one
        self.assertEqual(s.inferred.astype(bool).to_dict(), {1: True, 2: False, 4: True, 5: False, 6: False, 7: False})


if __name__ == "__main__":
    unittest.main()
