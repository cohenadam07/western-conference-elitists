"""College football plays: what a play gained, and who it belongs to (Dec 2026, B381 on).

    python3 pipeline/cfb/tests_b381.py

Every play below is made up, written the way ESPN writes them, unless a line says it is real.
"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["CFB_HOME"] = tempfile.mkdtemp(prefix="cfb-tests-")
sys.path[0] = str(Path(__file__).resolve().parents[2])      # not this folder: its numbers.py would hide Python's own

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pipeline.cfb import plays as P  # noqa: E402
from pipeline.cfb import teamgame as T  # noqa: E402
try:
    from pipeline.cfb import same_player as M  # noqa: E402
except ImportError:
    M = None

FLAGS = ["f_rush", "f_pass", "f_comp", "f_att", "f_sack", "f_int", "f_fum", "f_fum_lost", "f_kneel", "f_pen_noplay"]


def frame(rows):
    """Raw plays, as both routes hand them to plays.finish(). Each row overrides a 3rd and 8 at midfield."""
    out = []
    for i, r in enumerate(dict(r) for r in rows):
        x = dict(game_id=1, play_id=i + 1, season=2026, week=1, season_type=2, period=1, half=1, off=10.0, deff=20.0,
                 down=3.0, dist=8.0, ytg=50.0, secs_half=float(1800 - i), ptype="Rush", text="", yards=0)
        x.update({f: False for f in FLAGS})
        for f in r.pop("flags", ()):
            x["f_" + f] = True
        x.update(r)
        out.append(x)
    return pd.DataFrame(out)


def finished(rows):
    d = P.finish(frame(rows))
    d["sc"] = T.scrimmage(d)
    d["is_pass"], d["is_rush"] = d.sc & (d.cat == "pass"), d.sc & (d.cat == "rush")
    return d


PICK = dict(ptype="Pass Interception Return", yards=26, flags=("pass", "att", "int"),
            text="#7 A.One pass intercepted by #4 B.Two at HOM30 #4 B.Two return 26 yards to the AWY44")
MISS = dict(ptype="Pass Incompletion", yards=15, flags=("pass", "att"),
            text="A One pass incomplete to C Three for a 1ST down HOME Penalty, personal foul (15 Yards) to the Home 35")
CATCH = dict(ptype="Pass Reception", yards=22, flags=("pass", "att", "comp"), text="A One pass complete to C Three for 22 yds for a 1ST down")
RUN = dict(ptype="Rush", yards=9, flags=("rush",), text="D Four run for 9 yds for a 1ST down")


class Gains(unittest.TestCase):
    def test_an_interception_return_is_not_the_offence_gaining_yards(self):
        d = finished([PICK, MISS, CATCH, RUN])
        self.assertEqual(d.yards.tolist(), [0, 0, 22, 9])
        self.assertEqual(d.stat_yards.tolist(), [26, 15, 22, 9])           # ESPN's own number is kept beside it

    def test_a_turnover_is_no_conversion_and_no_explosive_play(self):
        lost = dict(ptype="Fumble Recovery (Opponent)", yards=20, flags=("pass", "att", "comp", "fum", "fum_lost"),
                    text="A One pass complete to C Three for 20 yds C Three fumbled, recovered by AWY B Two")
        d = T.outcomes(finished([PICK, lost, CATCH, RUN]))
        self.assertEqual(d.third.tolist(), [True] * 4)
        self.assertEqual(d.third_conv.tolist(), [False, False, True, True])
        self.assertEqual(d.expl.tolist(), [False, False, True, False])

    def test_a_fumble_play_gains_what_the_man_with_the_ball_gained(self):
        lost = dict(ptype="Fumble Recovery (Opponent)", flags=("rush", "fum", "fum_lost"))
        kept = dict(ptype="Fumble Recovery (Own)", flags=("pass", "sack", "fum"))
        rows = [
            (4, dict(lost, yards=76, text="D Four run for 4 yds to the HOM 46 D Four fumbled, recovered by AWY B Two , return for 76 yds")),
            (-3, dict(lost, yards=0, text="(04:10) Shotgun #2 D.Four rush left for 3 yards loss to the HOM47 fumbled by #2 D.Four at HOM48")),
            (0, dict(lost, yards=11, text="D Four run for no gain to the 50 D Four fumbled, recovered by AWY B Two")),
            (-6, dict(kept, yards=12, text="Shotgun #1 A.One sacked for loss of 6 yards to the HOM44 (#9 E.Five), fumble by #1 A.One recovered by HOM #3 F.Six return 12 yards")),
            (-7, dict(kept, yards=5, text="A One sacked by E Five for a loss of 7 yards to the HOM 43 A One fumbled, recovered by HOM")),
            # a call the review took back: the play that stood, not the one it replaced
            (0, dict(ptype="Pass Incompletion", yards=0, flags=("pass", "att", "fum"),
                     text="#1 A.One pass incomplete short left. CALL OVERTURNED. (Original Play: #1 A.One pass complete to #3 F.Six for 9 yards fumbled by #3 F.Six)")),
            # nothing says what he gained: left out, not the return and not zero
            (None, dict(ptype="Fumble Return Touchdown", yards=51, flags=("rush", "fum", "fum_lost"), text="B Two 51 Yd Fumble Return (G Seven Kick)")),
        ]
        got = finished([r for _, r in rows]).yards
        for (want, r), v in zip(rows, got):
            self.assertTrue(np.isnan(v) if want is None else v == want, f"{r['text']}: {v}, not {want}")

    def test_before_2014_espns_own_number_stands_where_the_text_has_none(self):
        text = "D Four rush, fumbled, recovered by AWY B Two at the HOM 46, B Two for 20 yards, to the HOM 26."
        run = dict(ptype="Fumble Recovery (Opponent)", yards=8, flags=("rush", "fum", "fum_lost"), text=text)
        sack = dict(run, yards=0, flags=("pass", "sack", "fum", "fum_lost"), text=text.replace("rush", "sacked"))
        self.assertEqual(finished([dict(run, season=2010)]).yards[0], 8)
        self.assertTrue(np.isnan(finished([dict(sack, season=2010)]).yards[0]))   # it never said how far back
        self.assertTrue(np.isnan(finished([run]).yards[0]))

    def test_an_impossible_gain_is_left_out_not_guessed(self):
        d = finished([dict(RUN, yards=561)])
        self.assertTrue(np.isnan(d.yards[0]))
        # real: the penalty on UConn's incompletion at Virginia, Sep 16 2017, was typed as 11,131 yards
        self.assertEqual(finished([dict(MISS, yards=11131)]).yards[0], 0)

    def test_a_kick_or_a_penalty_longer_than_the_field_is_left_out(self):
        """B486. The first four are ESPN's own numbers: a penalty in USC v Arizona State (Oct 27 2018), and kickoffs in Georgia
        State v Troy (Oct 4 2018), Baylor v Texas (Oct 13 2018) and Boise State v San Diego State (Sep 30 2022)."""
        kick = dict(ptype="Kickoff", text="E Five kickoff for 65 yds")
        back = dict(kick, ptype="Kickoff Return Touchdown", text="B Two 100 Yd Kickoff Return (E Five Kick)")
        d = finished([dict(ptype="Penalty", yards=-5114), dict(kick, yards=110), dict(kick, yards=127), dict(kick, yards=130),
                      dict(back, yards=100), dict(ptype="Penalty", yards=-15), dict(kick, yards=-100)])
        self.assertEqual([None if np.isnan(v) else v for v in d.yards], [None] * 4 + [100, -15, -100])
        self.assertEqual(d.stat_yards.tolist(), [-5114, 110, 127, 130, 100, -15, -100])
        self.assertFalse(d.sc.any())                                       # none is a play from scrimmage: no page counts it
        with self.assertRaisesRegex(SystemExit, "4 plays go further than the field is long"):
            P.check_gains(d.assign(yards=d.stat_yards), 2018)

    def test_the_gate_stops_a_season_whose_yards_changed_meaning(self):
        d = finished([PICK, MISS, CATCH, RUN] * 50)
        self.assertEqual(P.check_gains(d, 2026), 0)
        with self.assertRaises(SystemExit):
            P.check_gains(d.assign(yards=d.stat_yards), 2026)
        with self.assertRaises(SystemExit):
            P.check_gains(d.assign(ytg=5.0), 2026)                         # most plays longer than the field


def drive(n, start=900, **over):
    """n different snaps, 25 seconds apart."""
    return [dict(RUN, down=float(1 + i % 3), dist=float(10 - i % 3), ytg=float(80 - i), yards=i % 7, secs_half=float(start - 25 * i),
                 text=f"D Four run for {i % 7} yds to the HOM {20 + i}", rusher=4.0, **over) for i in range(n)]


def box(rushes, throws, game=1, team=10):
    return pd.DataFrame([dict(game_id=game, team_id=team, rushingAttempts=str(rushes), completionAttempts=f"9-{throws}")])


class Repeats(unittest.TestCase):
    def test_the_same_play_under_two_ids_is_one_play(self):
        rows = drive(30)
        d = finished(rows + rows[4:12] + rows[4:12])                       # a drive ESPN lists three times, out of order
        self.assertEqual(len(d), 30)
        self.assertEqual(d.yards.sum(), sum(r["yards"] for r in rows))

    def test_the_copy_that_names_the_men_is_kept(self):
        rows = drive(3)
        d = finished([dict(rows[0], rusher=np.nan)] + rows)
        self.assertEqual((len(d), d.rusher.tolist()), (3, [4.0] * 3))

    def test_a_game_two_crews_logged_is_brought_back_to_its_box_score(self):
        rows = drive(30)
        again = [dict(r, secs_half=r["secs_half"] - 4, text=r["text"] + " tackled by E Five", play_id=500 + i) for i, r in enumerate(rows[:8])]
        self.assertEqual(len(P.finish(frame(rows + again), box(21, 9))), 30)
        # a down played twice is no repeat while the team is not over its box score
        self.assertEqual(len(P.finish(frame(rows + again[:2]), box(23, 9))), 32)
        self.assertEqual(len(P.finish(frame(rows + again))), 38)           # and without a box nothing says which it is

    def test_the_gate_stops_a_season_with_games_listed_twice(self):
        rows = [dict(r, game_id=g) for g in range(1, 9) for r in drive(30)]
        d = P.finish(frame(rows))
        right = pd.concat([box(21, 9, g) for g in range(1, 9)])
        self.assertEqual(len(P.check_counts(d, right, 2026)), 0)
        with self.assertRaises(SystemExit):
            P.check_counts(d, pd.concat([box(16, 9, g) for g in range(1, 9)]), 2026)
        self.assertEqual(len(P.check_counts(d, box(0, 0), 2026)), 0)       # an empty box score is no evidence


def lines(*rows):
    """Box rows as ESPN gives them: (game, id, category, tackles)."""
    return pd.DataFrame([dict(game_id=g, season=2018, team_id=10, category=c, athlete_id=str(a), athlete_name="A Man", jersey="33", totalTackles=str(n))
                         for g, a, c, n in rows])


class OneManOneId(unittest.TestCase):
    """J.D. Davis (Clemson 2018) is 3728245 and 4420758 in the same box scores; 4258419 is a linebacker of 2017-20 and the
    running back Hunter Smith of 2022-26."""

    def test_every_reader_of_plays_sees_one_id(self):
        rows = [dict(RUN, season=2018, tk1=4420758.0, rusher=4258419.0), dict(RUN, season=2018, tk1=3728245.0, rusher=1.0)]
        d = finished(rows)
        self.assertEqual(d.tk1.tolist(), [3728245.0] * 2)
        self.assertEqual(d.rusher.tolist(), [42584191.0, 1.0])
        self.assertEqual(finished([dict(RUN, season=2025, rusher=4258419.0)]).rusher.tolist(), [4258419.0])

    def test_a_line_listed_twice_is_counted_once(self):
        b = M.box(lines((1, 3728245, "defensive", 3), (1, 4420758, "defensive", 3), (2, 4420758, "defensive", 4), (2, 5, "defensive", 4)), 2018)
        self.assertEqual(list(zip(b.game_id, b.athlete_id, b.totalTackles)), [(1, 3728245, "3"), (2, 3728245, "4"), (2, 5, "4")])

    def test_the_other_mans_photo_and_town_do_not_follow_a_split(self):
        r = pd.DataFrame([dict(team_id=2433, athlete_id=4258419, position_abbreviation="LB", height=71.0, headshot_href="x.png", birth_place_city="Little Rock"),
                          dict(team_id=2433, athlete_id=7, position_abbreviation="LB", height=70.0, headshot_href="y.png", birth_place_city="Monroe")])
        a, b = M.roster(r, 2018).to_dict("records")
        self.assertEqual((a["athlete_id"], a["position_abbreviation"]), (42584191, "LB"))
        self.assertTrue(all(pd.isna(a[c]) for c in ("height", "headshot_href", "birth_place_city")))
        self.assertEqual((b["athlete_id"], b["headshot_href"]), (7, "y.png"))
        self.assertEqual(M.roster(r, 2025).headshot_href.tolist(), ["x.png", "y.png"])

    def test_one_roster_row_a_man(self):
        r = pd.DataFrame([dict(team_id=228, athlete_id=4420758, jersey="33"), dict(team_id=228, athlete_id=3728245, jersey="33")])
        self.assertEqual(M.roster(r, 2018).athlete_id.tolist(), [3728245])

    def test_the_gate_names_a_new_pair_and_a_nine_season_career(self):
        from pipeline.cfb.identity import norm
        man = dict(fbs=True, stat_games=5, name="New Man", birth_place_city="Reno", birth_place_state="NV")
        ok = pd.DataFrame([dict(man, pid=1, season=2024), dict(man, pid=2, season=2025, birth_place_city="Elko")])
        M.gate(ok, norm)
        with self.assertRaisesRegex(SystemExit, "New Man of Reno, NV: 1 and 2"):
            M.gate(ok.assign(birth_place_city="Reno"), norm)
        with self.assertRaisesRegex(SystemExit, "id 1 has stats from 2016 to 2024"):
            M.gate(pd.DataFrame([dict(man, pid=1, season=y) for y in (2016, 2024)]), norm)
        with self.assertRaisesRegex(SystemExit, "should be read as 3728245"):
            M.gate(ok.assign(pid=[4420758, 2]), norm)

    def test_two_schools_need_a_reported_move(self):
        """Same name, town, number and build at two schools is not proof: such a pair stays two players."""
        for p in M.DOC["pairs"]:
            e = " ".join(p["evidence"])
            self.assertTrue(re.search(r"Both are at|\.(com|org|edu)|transfer portal has his move|NFL's player file", e), p["name"])

    def test_an_early_season_keeps_the_position_of_the_id_he_had_then(self):
        """Desmond Scott: a running back at Duke in 2010 and 2011 (501066), a receiver in 2012 (482757)."""
        from pipeline.cfb import identity as I
        self.assertEqual(M.MAP[501066], 482757)
        self.assertEqual(I.dropped_ids(["501066", "7", None]), [501066])
        self.assertEqual(I.dropped_ids(["501066", "482757"]), [])
        e = pd.DataFrame([dict(pid=482757, season=0, pos="WR"), dict(pid=482757, season=2010, pos="RB"), dict(pid=7, season=0, pos="QB")])
        self.assertEqual(I.of_season(e, 2010).pos.to_dict(), {482757: "RB", 7: "QB"})
        self.assertEqual(I.of_season(e, 2012).pos.to_dict(), {482757: "WR", 7: "QB"})

    def test_a_rebuild_keeps_a_published_accent(self):
        from pipeline.cfb.build import spelled
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "cfb" / "s").mkdir(parents=True)
            (Path(t) / "cfb" / "s" / "2026.json").write_text(json.dumps(dict(season=2026, cols=["id", "name"], players=[[1, "Ch\u00e9 Ojarikre"], [2, "Al Moe"]])))
            self.assertEqual(spelled({1: "Che Ojarikre", 2: "Al Moe Jr."}, t), {1: "Ch\u00e9 Ojarikre", 2: "Al Moe Jr."})

    def test_an_old_link_still_finds_the_man(self):
        """build.write_static puts the ids that were joined in search.json, and the page reads them before it looks him up."""
        root = Path(M.__file__).parents[2]
        self.assertIn('"moved": {str(a): b for a, b in sorted(MAP.items())}', (root / "pipeline/cfb/build.py").read_text())
        self.assertNotIn(M.MAP[4420758], M.MAP)            # one hop is enough: nobody is kept under an id that moved

    def test_no_pair_without_two_facts(self):
        import json
        import tempfile
        x = json.load(open(M.LIST))
        x["pairs"][0]["evidence"] = x["pairs"][0]["evidence"][:1]
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(x, f)
            f.flush()
            with self.assertRaises(SystemExit):
                M.load(f.name)


def sack(text, yards, **over):
    return dict(ptype="Sack", yards=yards, text=text, flags=("pass", "sack"), **over)


class SackYards(unittest.TestCase):
    """B388. ESPN's number for a sack is 0 in 2009-2012 and half the loss when two men share it since 2025."""

    def test_the_loss_is_the_texts(self):
        d = finished([sack("(08:16) Shotgun #10 H.Watson sacked for loss of 7 yards to the SAM47 (#32 E.Baldwin, #7 K.Johnson)", -4),
                      sack("Kevin Riley sacked by Brian Price for a loss of 4 yards to the Cal 6.", 0, season=2009),
                      sack("Tanner Lee sacked by Brandon Williams for 0 yards to the Tulan 26", 0, season=2014)])
        self.assertEqual(d.yards.tolist(), [-7.0, -4.0, 0.0])

    def test_2021s_for_0_yards_is_read_from_the_next_snap_or_left_out(self):
        t = "Matt Myers sacked by Blaine Spires for 0 yards to the Buff 13"
        d = finished([sack(t, 0, season=2021, down=2, ytg=80), dict(RUN, season=2021, down=3, ytg=87),
                      sack(t, 0, season=2021, down=3, ytg=70), dict(RUN, season=2021, down=1, ytg=70, off=20.0)])
        self.assertEqual(d.yards[0], -7.0)
        self.assertTrue(np.isnan(d.yards[2]))

    def test_the_gate_stops_a_season_whose_sacks_lose_nothing(self):
        d = finished([sack("sacked", 0, season=2030)] * 11 + [RUN])
        with self.assertRaisesRegex(SystemExit, "11 of 11 sacks lost no yards"):
            P.check_gains(d, 2030)


def punts(*rows):
    """(yards to go, yards of the punt, return, text)."""
    return pd.DataFrame([dict(game_id=1, off=10, punter=7.0, cat="punt", ptype="Punt", ytg=float(a), yds_punted=float(b), yds_punt_ret=c, text=t)
                         for a, b, c, t in rows])


class Punts(unittest.TestCase):
    """B386. Braden Mann, Texas A&M at Mississippi State and at Alabama, Oct 27 and Sep 22 2018 (real plays)."""

    def test_the_inside_20_and_touchbacks_are_counted_from_the_plays(self):
        from pipeline.cfb import pgx
        d = punts((76, 54, -1.0, "Braden Mann punt for 54 yds , Deddrick Thomas returns for a loss of 1 yard to the MisSt 21"),
                  (39, 28, None, "Braden Mann punt for 28 yds, downed at the MisSt 11"),
                  (62, 42, None, "Braden Mann punt for 42 yds, fair catch by Deddrick Thomas at the MisSt 20"),
                  (65, 65, None, "Braden Mann punt for 65 yds for a touchback"),
                  (66, 61, 39.0, "Braden Mann punt for 61 yds , Jaylen Waddle returns for 39 yds to the Alab 44"))
        r = pgx.punts_placed(d).iloc[0]
        self.assertEqual((r.n_in20, r.n_tb), (1.0, 1.0))        # the 20 itself is not inside it; a return out of it undoes it

    def test_an_empty_column_stops_the_season(self):
        from pipeline.cfb import pgx
        b = pd.DataFrame(dict(bp_punts=[600.0], bp_in20=[14.0]))
        with self.assertRaisesRegex(SystemExit, "punts inside the 20"):
            pgx.check_punts(b, 2027)
        pgx.check_punts(b.assign(bp_in20=200.0), 2027)


class Pace(unittest.TestCase):
    """B387. Made-up games: 25 seconds a snap, with the clock logged on every snap, or on every other one."""

    def pace(self, step):
        from unittest import mock
        from pipeline.cfb import tgx
        n = 40
        clock = [1800 - 25 * (i - i % step) for i in range(n)]
        d = pd.DataFrame(dict(game_id=1, halfb=1, secs_half=[float(v) for v in clock], sc=True, twomin=False, is_pass=False, is_rush=True, f_att=False,
                              f_sack=False, f_comp=False, epa=0.0, expl=False, mid8=False, early=True, off=10))
        same = lambda x, *a: x
        with mock.patch.multiple(tgx.expand, charted=same, enrich=same, outcome_cols=same):
            return tgx.prepare(d, 2018, None)

    def test_a_game_with_a_stuck_clock_is_not_a_fast_game(self):
        good, stuck = self.pace(1), self.pace(2)
        self.assertEqual(good.pace_s.sum() / good.pace_n.sum(), 25.0)
        self.assertEqual(int(stuck.pace_n.sum()), 0)


class NotTracked(unittest.TestCase):
    """B387, B388. A season with nothing behind a stat says not tracked, never 0."""

    def test_the_years(self):
        from pipeline.cfb import config as C
        for key, first, last in (("sec_play", 2024, 2026), ("two_rate", 2014, 2026), ("to_g", 2009, 2020), ("off_epa", 2009, 2026), ("off_press", 2025, 2026)):
            self.assertEqual([y for y in range(2009, 2027) if C.team_tracked(key, y)], list(range(first, last + 1)), key)
        self.assertEqual({s.key: s.start for s in C.STATS if s.key.endswith("_frec")}, dict(dl_frec=2016, lb_frec=2016, db_frec=2016))

    def test_the_page_is_told_the_years(self):
        from pipeline.cfb import site
        r = {s["key"]: s for s in site.registry_doc()["team_stats"]}
        self.assertEqual((r["sec_play"]["start"], r["to_g"]["start"], r["to_g"]["last"], r["two_rate"]["start"]), (2024, 2009, 2020, 2014))
        self.assertNotIn("last", r["off_epa"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
