"""B148: a man ESPN's box lists twice.

ESPN's box repeats a man under a second id with the same line: 2018-19 Isaiah Canaan (18 games) and Corey
Brewer (8), 2019-20 Daryl Macon (3), the 29 such games in 25 seasons. Both rows counted, so the box had his
points twice and, where he started, six starters; NBA Coaching took 21 of the games' play-by-play for broken
(pbp_ok) and blanked their possessions, pace and ratings. espn_source.box_repeats finds the repeat and keeps
the row the plays name; fetch_season, parse_game, SeasonTables, ext_pbp.season_counts and gamefile.game take
it out. The fixtures are two of the games as NBA Savant's ESPN cache has them:
  401070716  DEN v PHX, Oct 20 2018: Canaan started, 15 points, under 4412182 and 2490589; the plays name 2490589
  401071433  MIN v MEM, Jan 30 2019: Canaan (Minnesota by then) under the same two ids; the plays name 4412182

    python3 pipeline/basketball/tests_b148.py
"""
import contextlib
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_source as S  # noqa: E402
import espn_tables as T  # noqa: E402
import ext_pbp as P  # noqa: E402
import gamefile as GF  # noqa: E402
import refresh_live as R  # noqa: E402
import withwithout as WW  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


LINE = dict(min=21.0, pts=5.0, fgm=2, fga=5, fg3m=1, fg3a=4, ftm=0, fta=0, oreb=1.0, dreb=2.0, reb=3.0, ast=3.0,
            tov=0.0, stl=0.0, blk=0.0, pf=0.0)


def row(eid, name="Isaiah Canaan", team="PHX", **kw):
    return {"eid": eid, "name": name, "team": team, "starter": False, "dnp": False, "pm": 0.0, **LINE, **kw}


def game(players, named=("2",)):
    return {"gid": "1", "home": "PHX", "away": "IND", "players": players,
            "plays": [{"ath": [e]} for e in named]}


class Rule(unittest.TestCase):
    def test_the_row_the_plays_name_is_kept(self):
        self.assertEqual(S.box_repeats(game([row("1"), row("2")])), ({"1"}, []))

    def test_the_plays_decide_not_the_order(self):
        self.assertEqual(S.box_repeats(game([row("2"), row("1")], named=("1",))), ({"2"}, []))

    def test_plays_naming_neither_or_both_settle_nothing(self):
        self.assertEqual(S.box_repeats(game([row("1"), row("2")], named=())), (set(), [["1", "2"]]))
        self.assertEqual(S.box_repeats(game([row("1"), row("2")], named=("1", "2"))), (set(), [["1", "2"]]))

    def test_a_different_line_is_not_a_repeat(self):
        self.assertEqual(S.box_repeats(game([row("1"), row("2", pts=7.0)])), (set(), []))

    def test_a_row_without_minutes_is_not_a_repeat(self):
        # 2005-06: Boniface N'Dong's second id, empty, beside his line; and two empty rows
        self.assertEqual(S.box_repeats(game([row("1", min=0.0), row("2", min=0.0)])), (set(), []))
        self.assertEqual(S.box_repeats(game([row("1", dnp=True), row("2", dnp=True)])), (set(), []))

    def test_another_team_or_name_is_another_man(self):
        self.assertEqual(S.box_repeats(game([row("1", team="IND"), row("2")])), (set(), []))
        self.assertEqual(S.box_repeats(game([row("1", name="Corey Brewer"), row("2")])), (set(), []))

    def test_names_compare_as_the_matcher_reads_them(self):
        self.assertEqual(S.box_repeats(game([row("1", name="Boniface N&apos;Dong"), row("2", name="Boniface N'Dong")])),
                         ({"1"}, []))

    def test_without_repeats_is_the_same_game_when_nothing_repeats(self):
        g = game([row("1"), row("2", pts=7.0)])
        self.assertIs(S.without_repeats(g), g)

    def test_without_repeats_drops_only_the_repeat(self):
        g = game([row("1"), row("2"), row("3", name="Mikal Bridges")])
        self.assertEqual([b["eid"] for b in S.without_repeats(g)["players"]], ["2", "3"])
        self.assertEqual(len(g["players"]), 3)                 # the caller's game is left as it was


class RuleEdges(unittest.TestCase):
    """The reviewer's survivors (Dec 19): each of these passed a planted error the tests above let through."""

    def test_every_stat_is_in_the_line(self):
        for k in LINE:                     # this file's own list of the box's stats, not espn_source's _LINE
            self.assertEqual(S.box_repeats(game([row("1"), row("2", **{k: LINE[k] + 1})])), (set(), []), k)

    def test_one_minute_is_on_the_floor(self):
        # Daryl Macon has 1 minute in two of the 29 (401160629, 401160996)
        self.assertEqual(S.box_repeats(game([row("1", min=1.0), row("2", min=1.0)])), ({"1"}, []))

    def test_any_man_a_play_names_counts(self):
        g = game([row("1"), row("2")], named=())
        g["plays"] = [{"ath": ["9", "2"]}]                  # the second man on an assist or a block
        self.assertEqual(S.box_repeats(g), ({"1"}, []))


class Fixtures(unittest.TestCase):
    def test_the_two_games(self):
        self.assertEqual(S.box_repeats(fixture("401070716")), ({"4412182"}, []))
        self.assertEqual(S.box_repeats(fixture("401071433")), ({"2490589"}, []))

    def test_the_game_reads_whole_again(self):
        # on main: pbp_ok and stints_ok false, Phoenix with six starters
        x = GF.game(fixture("401070716"))
        self.assertTrue(x["pbp_ok"])
        self.assertTrue(x["stints_ok"])
        self.assertEqual(sum(1 for v in x["players"].values() if v["starter"] and v["team"] == "PHX"), 5)
        self.assertEqual(x["box_repeats"], {"dropped": ["4412182"], "undecided": []})
        self.assertNotIn("4412182", x["players"])

    def test_the_team_line_has_five_starters(self):
        x = GF.game(fixture("401070716"))
        self.assertEqual(len(next(t for t in x["team"].values() if t["espn"] == "PHX")["starters"]), 5)

    def test_a_repeat_the_plays_cannot_settle_reaches_the_note(self):
        g = fixture("401070716")
        for p in g["plays"]:
            p["ath"] = [a for a in (p.get("ath") or []) if a != "2490589"]      # the plays name neither id
        x = GF.game(g)
        self.assertEqual(x["box_repeats"], {"dropped": [], "undecided": [["2490589", "4412182"]]})
        self.assertIn("4412182", x["players"])                                    # and both stay

    def test_after_the_trade_the_other_id(self):
        x = GF.game(fixture("401071433"))
        self.assertTrue(x["pbp_ok"])
        self.assertIn("4412182", x["players"])
        self.assertNotIn("2490589", x["players"])

    def test_a_game_without_a_repeat_has_no_note(self):
        g = fixture("401070716")
        g["players"] = [b for b in g["players"] if b["eid"] != "4412182"]
        self.assertNotIn("box_repeats", GF.game(g))

    def test_parse_game_seats_five(self):
        # passes on main too (period 1 falls back to the plays with six box starters); the next test is the fix's
        st = T.parse_game(fixture("401070716"))["stints"][0]
        self.assertEqual({t: len(v) for t, v in st.on.items()}, {"DEN": 5, "PHX": 5})

    def test_parse_game_itself_drops_the_repeat(self):
        self.assertNotIn("4412182", T.parse_game(fixture("401070716"))["team_of"])

    def test_with_without_trusts_the_box(self):
        # withwithout builds its box from the game it is given: with the repeat, the box has 15 points too many
        # and none of the game's with/without lines are reconciled to it (22 of the 29 on main)
        rows, rec = WW.game_rows(fixture("401070716"))
        self.assertEqual(rec["blank_box"], 0)
        self.assertFalse(any("4412182" in u["box"] for u in rows.values()))

    def test_the_play_by_play_counts_one_start(self):
        c = P.season_counts([fixture("401070716")], T.parse_game)
        self.assertEqual((c["2490589"].get("starts"), c.get("4412182", {}).get("starts")), (1, None))

    def test_season_tables_hold_one_row(self):
        t = T.SeasonTables("2018-19", [fixture("401070716")], {}, {}, log=lambda *a: None)
        self.assertEqual([b["eid"] for b in t.parsed[0]["g"]["players"]].count("4412182"), 0)


class Fetch(unittest.TestCase):
    """fetch_season, NBA Savant's reader of the cache (espn_history, the cloud refresh), on a cache of its own."""

    def test_the_cached_game_comes_back_without_the_repeat(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "games"))
            with open(os.path.join(d, "games", "VERSION"), "w") as fh:
                fh.write("4")
            shutil.copy(os.path.join(FIX, "espn-401070716.json.gz"), os.path.join(d, "games", "401070716.json.gz"))
            saved = S.season_events
            S.season_events = lambda season, through=None, cache_dir=None: [("401070716", "2018-10-20", "STATUS_FINAL", 2)]
            try:
                games = S.fetch_season("2018-19", d, log=lambda *a: None)
            finally:
                S.season_events = saved
            self.assertTrue(os.path.exists(os.path.join(d, "games", "401070716.json.gz")))   # the cache kept
            self.assertEqual([b["eid"] for b in games[0]["players"]].count("4412182"), 0)
        finally:
            shutil.rmtree(d)


class Gate(unittest.TestCase):
    def test_an_unsettled_repeat_is_named(self):
        proc = {"games": [{"gid": "1", "date": "2018-10-20", "box_repeats": {"dropped": [], "undecided": [["1", "2"]]}},
                          {"gid": "2", "date": "2018-10-21", "box_repeats": {"dropped": ["3"], "undecided": []}},
                          {"gid": "3", "date": "2018-10-22"}]}
        self.assertEqual(R.repeats_check(proc),
                         ["game 1 (2018-10-20): ESPN ids 1, 2 have one box line, and the plays do not name exactly one of them"])

    def test_it_stops_the_publish(self):
        proc = {"games": [{"gid": "1", "date": "2012-10-30", "stype": 2,
                           "box_repeats": {"dropped": [], "undecided": [["1", "2"]]}}]}
        fake = types.ModuleType("process")
        fake.load = lambda season: proc
        quiet = {"notes": [], "warnings": [], "problems": [], "covered": {}}
        stubs = dict(newest_date=lambda path: "2012-10-30", game_ids_check=lambda *a: [], finals_check=lambda *a: ([], 0),
                     stints_check=lambda *a: [], rotation_check=lambda *a: [], pages_check=lambda *a: [],
                     moves_check=lambda *a: [], standing_check=lambda *a, **k: quiet)
        for k in ("ids_check", "cards_through", "sides_check"):
            if hasattr(R, k):
                stubs[k] = (lambda *a: None) if k == "cards_through" else (lambda *a: [])
        if hasattr(R, "nba_gids_check"):        # B77's gate (#198): the NBA's game ids, against its log
            stubs.update(game_log=lambda season: (None, "no log in this test", False), nba_gids_check=lambda *a: ([], []))
        saved = {k: getattr(R, k) for k in stubs}
        old = sys.modules.get("process")
        sys.modules["process"] = fake
        out = io.StringIO()
        try:
            for k, v in stubs.items():
                setattr(R, k, v)
            with contextlib.redirect_stdout(out):
                rc = R.check_data_room("/nonexistent", "2012-13")
            proc["games"][0]["box_repeats"]["undecided"] = []
            with contextlib.redirect_stdout(io.StringIO()):
                rc_clean = R.check_data_room("/nonexistent", "2012-13")
        finally:
            for k, v in saved.items():
                setattr(R, k, v)
            if old is None:
                sys.modules.pop("process", None)
            else:
                sys.modules["process"] = old
        self.assertEqual((rc, rc_clean), (4, 0))
        self.assertIn("::error::NBA Coaching Savant box score 2012-13: game 1", out.getvalue())


class EverySeason(unittest.TestCase):
    def test_the_macs_strict_run_reads_every_season_for_it(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "games"))
            for name, und in (("2018-19", [["1", "2"]]), ("2019-20", [])):
                with gzip.open(os.path.join(d, "games", f"{name}.json.gz"), "wt") as fh:
                    json.dump({"games": [{"gid": "7", "date": "2018-10-20", "home": "PHX", "away": "DEN", "players": {}, "stints": [],
                                          "box_repeats": {"dropped": [], "undecided": und}}]}, fh)
            problems, n = R.sides_all(d)
        finally:
            shutil.rmtree(d)
        self.assertEqual((n, problems), (2, ["2018-19: game 7 (2018-10-20): ESPN ids 1, 2 have one box line, and the plays "
                                              "do not name exactly one of them (B148)"]))


class GateEdges(unittest.TestCase):
    def test_every_game_and_every_group(self):
        proc = {"games": [{"gid": "1", "date": "d"},
                          {"gid": "2", "date": "d", "box_repeats": {"dropped": [], "undecided": [["1", "2"], ["3", "4"]]}}]}
        self.assertEqual([x.split(":")[0] for x in R.repeats_check(proc)], ["game 2 (d)", "game 2 (d)"])
        self.assertIn("ESPN ids 3, 4", R.repeats_check(proc)[1])

    def _season(self, d, name, und):
        with gzip.open(os.path.join(d, "games", f"{name}.json.gz"), "wt") as fh:
            json.dump({"games": [{"gid": "7", "date": "2018-10-20", "home": "PHX", "away": "DEN", "players": {}, "stints": [],
                                  "box_repeats": {"dropped": [], "undecided": und}}]}, fh)

    def test_not_only_the_first_season(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "games"))
            self._season(d, "2018-19", [])
            self._season(d, "2019-20", [["1", "2"]])
            problems, n = R.sides_all(d)
        finally:
            shutil.rmtree(d)
        self.assertEqual((n, [p[:8] for p in problems]), (2, ["2019-20:"]))

    def test_the_command_fails_on_a_repeat(self):
        d = tempfile.mkdtemp()
        quiet = {"notes": [], "warnings": [], "problems": [], "covered": {}}
        saved = R.standing_check
        R.standing_check = lambda *a, **k: quiet
        try:
            os.makedirs(os.path.join(d, "games"))
            self._season(d, "2018-19", [["1", "2"]])
            with contextlib.redirect_stdout(io.StringIO()):
                rc = R.standing_cli("/nonexistent", d)
        finally:
            R.standing_check = saved
            shutil.rmtree(d)
        self.assertEqual(rc, 1)


class Fingerprint(unittest.TestCase):
    def test_the_rule_is_in_the_reprocess_fingerprint(self):
        # a change to the rule must re-read the Mac's season files, though it lives in espn_source
        import process as PR
        before = PR.parser_version()
        saved = S._LINE
        S._LINE = saved[:-1]
        try:
            self.assertNotEqual(PR.parser_version(), before)
        finally:
            S._LINE = saved
        self.assertEqual(PR.parser_version(), before)

    def test_namematch_whole_is_in_it(self):
        # norm reads namematch's tables, not only its own source
        import process as PR
        here = os.path.join(HERE, "namematch.py")
        src = open(here, "rb").read()
        before = PR.parser_version()
        try:
            with open(here, "ab") as fh:
                fh.write(b"\n# a change\n")
            self.assertNotEqual(PR.parser_version(), before)
        finally:
            with open(here, "wb") as fh:
                fh.write(src)
        self.assertEqual(PR.parser_version(), before)


if __name__ == "__main__":
    unittest.main()
