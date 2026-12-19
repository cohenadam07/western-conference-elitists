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


if __name__ == "__main__":
    unittest.main(verbosity=1)
