"""The NBA's game ids in NBA Coaching Savant and the Data Room (Dec 2026, B76 and B77). Offline: the game logs are
written here by hand, in the engine cache's own format. Each check fails on the code before the fix.

    python3 -W ignore pipeline/basketball/coaching/test_nba_ids.py

B77: nba.games.nba_gid was empty for 322 of 2026-27's 410 games. The ids come from the NBA's game log, which only the
     Mac can fetch, and the cloud's coaching refresh read it from the engine's cache alone. The Mac's tracking export
     now ships the log, and registry.game_logs / playin_scores / process.nba_game_index read it from that upload
     (BCS_NBA_TABLES) when the cache has none.
B76: nba.player_game_onoff had a null game_id for the neutral-site games (five a season in 2024-25 and 2025-26). The
     NBA logs them with both teams as visitors, so process.nba_game_index found no home row and the ESPN game, its
     stints and its on/off rows never got the NBA's id.
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import pandas as pd  # noqa: E402

SEASON = "2026-27"


def log_frame(rows):
    """A LeagueGameLog table: (game id, date, team, matchup, W/L, points, plus-minus) per team-game."""
    ids = {"DEN": 1610612743, "IND": 1610612754, "BOS": 1610612738, "NYK": 1610612752}
    return pd.DataFrame([dict(SEASON_ID="22026", TEAM_ID=ids[t], TEAM_ABBREVIATION=t, GAME_ID=g, GAME_DATE=d, MATCHUP=m, WL=wl,
                              PTS=pts, PLUS_MINUS=pm) for g, d, t, m, wl, pts, pm in rows])


ROWS = [("0022600001", "2026-10-20", "NYK", "NYK vs. BOS", "W", 110, 5), ("0022600001", "2026-10-20", "BOS", "BOS @ NYK", "L", 105, -5),
        # Mexico City, Nov 7 2026: the NBA lists both sides as visitors
        ("0022600189", "2026-11-07", "DEN", "DEN @ IND", "W", 114, 12), ("0022600189", "2026-11-07", "IND", "IND @ DEN", "L", 102, -12)]


class Env:
    """An empty engine cache (the cloud) and an upload holding this season's regular-season log under its cache key."""

    def __enter__(self):
        import savant_engine as E
        self.savant, self.upload = tempfile.mkdtemp(), tempfile.mkdtemp()
        os.makedirs(os.path.join(self.savant, "cache"))
        key = E._key("LeagueGameLog", dict(season=SEASON, season_type_all_star="Regular Season", player_or_team_abbreviation="T"), 0)
        with gzip.open(os.path.join(self.upload, key + ".json.gz"), "wt") as g:
            g.write(log_frame(ROWS).to_json())
        pkey = E._key("LeagueGameLog", dict(season=SEASON, season_type_all_star="PlayIn", player_or_team_abbreviation="T"), 0)
        with gzip.open(os.path.join(self.upload, pkey + ".json.gz"), "wt") as g:
            g.write(log_frame([("0052600101", "2027-04-14", "BOS", "BOS vs. NYK", "W", 101, 3),
                               ("0052600101", "2027-04-14", "NYK", "NYK @ BOS", "L", 98, -3)]).to_json())
        with open(os.path.join(self.upload, "manifest.json"), "w") as f:
            json.dump({"season": SEASON, "game_log": {"Regular Season": {"key": key, "games": 2, "through": "2026-11-07"}}}, f)
        self.saved = {k: os.environ.get(k) for k in ("BCS_NBA_TABLES",)}
        os.environ["BCS_NBA_TABLES"] = self.upload
        import process as P
        import registry as RG
        self.mods = (RG, P)
        self.was = (RG.SAVANT, P.SAVANT)
        RG.SAVANT = P.SAVANT = self.savant
        return self

    def __exit__(self, *exc):
        RG, P = self.mods
        RG.SAVANT, P.SAVANT = self.was
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class B77(unittest.TestCase):
    def test_the_cloud_reads_the_season_log_from_the_macs_upload(self):
        with Env() as env:
            RG, _ = env.mods
            logs = RG.game_logs()
        rows = logs.get(SEASON) or []
        self.assertEqual(len(rows), 4, "the schedule is the NBA's log, not empty")
        self.assertEqual(sorted({r["gid"] for r in rows}), ["0022600001", "0022600189"])

    def test_without_the_upload_there_is_no_log(self):
        with Env() as env:
            RG, _ = env.mods
            os.environ.pop("BCS_NBA_TABLES")
            self.assertNotIn(SEASON, RG.game_logs())

    def test_the_processing_join_reads_it_too(self):
        with Env() as env:
            _, P = env.mods
            ix = P.nba_game_index(SEASON)
        self.assertEqual(ix[("2026-10-20", "NYK")], ("0022600001", "Regular Season", "BOS"))

    def test_the_mac_export_ships_the_log_and_names_it_in_the_manifest(self):
        src = open(os.path.join(HERE, "..", "export_tracking.py")).read()
        self.assertIn('for st in ("Regular Season", "Playoffs", "PlayIn")', src)
        self.assertIn("_LGL.LeagueGameLog", src)
        self.assertIn('"game_log": game_log', src)
        import espn_shim as SH
        # not a Mac table: the cloud's shim keeps answering LeagueGameLog from ESPN, so NBA Savant does not change
        self.assertFalse(SH.is_mac_table("LeagueGameLog", dict(season=SEASON, season_type_all_star="Regular Season",
                                                                player_or_team_abbreviation="T")))


    def test_the_play_in_scores_come_from_the_upload_too(self):
        with Env() as env:
            RG, _ = env.mods
            self.assertEqual(RG.playin_scores(SEASON), {("2027-04-14", "BOS"): 101, ("2027-04-14", "NYK"): 98})

    def test_the_cloud_refresh_hands_the_upload_to_the_build(self):
        import inspect
        import refresh_live as RL
        src = inspect.getsource(RL.main)
        self.assertIn('os.environ["BCS_NBA_TABLES"] = a.tracking', src)
        self.assertRegex(inspect.getsource(RL.check_data_room), r"(?<![\w.])nba_gids_check\(")    # B77's, not B141's ids_check


class B76(unittest.TestCase):
    def test_a_game_listed_with_two_visitors_is_indexed_under_both(self):
        with Env() as env:
            _, P = env.mods
            ix = P.nba_game_index(SEASON)
        self.assertEqual(ix[("2026-11-07", "IND")], ("0022600189", "Regular Season", "DEN"))
        self.assertEqual(ix[("2026-11-07", "DEN")], ("0022600189", "Regular Season", "IND"))

    def test_the_espn_game_gets_its_id_whichever_side_espn_calls_home(self):
        with Env() as env:
            _, P = env.mods
            ix = P.nba_game_index(SEASON)
            for home, away in (("IND", "DEN"), ("DEN", "IND")):
                g = [dict(gid="401909938", date="2026-11-07", home=home, away=away)]
                self.assertEqual(P.join_nba_ids(g, ix), 1)
                self.assertEqual(g[0]["nba_gid"], "0022600189")


def table(rows, cols):
    path = tempfile.mktemp(suffix=".json.gz")
    with open(path, "wb") as f:
        f.write(gzip.compress(json.dumps({"columns": cols, "rows": rows}).encode()))
    return path


GCOLS = ["gid", "nba_gid", "date", "type", "team", "home"]
GOOD = [["401", "0022600001", "2026-10-20", "RS", "NYK", True], ["401", "0022600001", "2026-10-20", "RS", "BOS", False],
        ["402", "0022600189", "2026-11-07", "RS", "IND", True], ["402", "0022600189", "2026-11-07", "RS", "DEN", False],
        ["403", None, "2026-11-08", "RS", "NYK", True], ["403", None, "2026-11-08", "RS", "BOS", False]]
SCOLS = ["gid", "nba_gid", "period"]
SGOOD = [["401", "0022600001", 1], ["402", "0022600189", 1], ["403", None, 1]]


class Gate(unittest.TestCase):
    """refresh_live.nba_gids_check, the refresh's gate for B76 and B77, on hand-made tables; the log is ROWS (through Nov 7)."""

    def check(self, games=GOOD, stints=SGOOD, log=True, required=True):
        return __import__("refresh_live").nba_gids_check(table(games, GCOLS), table(stints, SCOLS),
                                                    log_frame(ROWS) if log else None, required)

    def edit(self, rows, i, col, value, cols=GCOLS):
        out = [list(r) for r in rows]
        out[i][cols.index(col)] = value
        return out

    def test_the_good_tables_pass(self):
        self.assertEqual(self.check(), ([], []))
        self.assertEqual(self.check(log=False), ([], []))      # game 403 is on the newest date: the log may not have it yet

    def test_a_game_without_its_id_fails(self):
        g = self.edit(self.edit(GOOD, 0, "nba_gid", None), 1, "nba_gid", None)
        self.assertIn("without the NBA's id: 2026-10-20 401", self.check(g)[0][0])

    def test_a_game_on_the_logs_last_date_counts(self):
        g = self.edit(self.edit(GOOD, 2, "nba_gid", None), 3, "nba_gid", None)
        self.assertIn("2026-11-07 402", self.check(g)[0][0])

    def test_another_games_id_fails(self):
        g = self.edit(self.edit(GOOD, 0, "nba_gid", "0022600189"), 1, "nba_gid", "0022600189")
        g = self.edit(self.edit(g, 2, "nba_gid", "0022600001"), 3, "nba_gid", "0022600001")       # the two swapped
        p = " ".join(self.check(g, [["401", "0022600189", 1], ["402", "0022600001", 1], ["403", None, 1]])[0])
        self.assertIn("another game in the NBA's log", p)

    def test_an_id_on_two_games_fails(self):
        g = self.edit(self.edit(GOOD, 4, "nba_gid", "0022600001"), 5, "nba_gid", "0022600001")
        self.assertIn("not on exactly the two rows of one game", " ".join(self.check(g)[0]))

    def test_an_id_out_of_the_nbas_form_fails(self):
        for bad in ("22600001", 22600001):
            g = self.edit(self.edit(GOOD, 0, "nba_gid", bad), 1, "nba_gid", bad)
            self.assertIn("not in the NBA's form", " ".join(self.check(g)[0]))

    def test_stints_without_their_games_id_fail(self):
        for bad in (None, "0022600001"):
            self.assertIn("stints lack the NBA id", " ".join(self.check(stints=self.edit(SGOOD, 1, "nba_gid", bad, SCOLS))[0]))

    def test_no_log_and_no_ids_fails_unless_the_upload_predates_the_log(self):
        g = self.edit(self.edit(GOOD, 0, "nba_gid", None), 1, "nba_gid", None)
        p, w = self.check(g, log=False)
        self.assertIn("no NBA game log to fill them", p[0])
        p, w = self.check(g, log=False, required=False)
        self.assertEqual(p, [])
        self.assertIn("no NBA game log to fill them", w[0])

    def test_which_uploads_must_carry_the_log(self):
        import refresh_live as RL
        with Env() as env:
            df, where, req = RL.game_log(SEASON)
            self.assertEqual((len(df), req), (4, True))
            m = os.path.join(env.upload, "manifest.json")
            for manifest, required in (({"season": SEASON}, False), ({"season": SEASON, "game_log": {}}, True)):
                with open(m, "w") as f:
                    json.dump(manifest, f)
                df, where, req = RL.game_log(SEASON)
                self.assertEqual((df, req), (None, required), where)
            os.remove(m)
            self.assertEqual(RL.game_log(SEASON)[0::2], (None, True))


if __name__ == "__main__":
    unittest.main(verbosity=1)
