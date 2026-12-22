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
B152: none of the 37 play-in games of 2019-20 to 2025-26 had nba_gid in nba.games, though every playoff game did:
     process.nba_game_index read the regular-season and playoff logs only. On the Mac's processed seasons the new
     index gives all 37 the play-in log's game (same date, same two teams) and changes no other game's id.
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


# B152's hand-checked cases: the NBA's play-in log (engine cache, Dec 19 2026) and the ESPN game the Mac processed.
# The scores are the published results: Portland 126-122 Memphis (Aug 15 2020, the bubble), Golden State 121-116
# Memphis (Apr 15 2025), Miami 123-114 at Atlanta (Apr 18 2025), Charlotte 127-126 Miami (Apr 14 2026).
PLAYIN = {"2019-20": [("0051900111", "2020-08-15", 1610612757, "POR", "POR vs. MEM", "W", 126, 4),
                      ("0051900111", "2020-08-15", 1610612763, "MEM", "MEM @ POR", "L", 122, -4)],
          "2024-25": [("0052400121", "2025-04-15", 1610612763, "MEM", "MEM @ GSW", "L", 116, -5),
                      ("0052400121", "2025-04-15", 1610612744, "GSW", "GSW vs. MEM", "W", 121, 5),
                      ("0052400201", "2025-04-18", 1610612737, "ATL", "ATL vs. MIA", "L", 114, -9),
                      ("0052400201", "2025-04-18", 1610612748, "MIA", "MIA @ ATL", "W", 123, 9)],
          "2025-26": [("0052500111", "2026-04-14", 1610612748, "MIA", "MIA @ CHA", "L", 126, -1),
                      ("0052500111", "2026-04-14", 1610612766, "CHA", "CHA vs. MIA", "W", 127, 1)]}
ESPN = [("2019-20", "401236333", "2020-08-15", "POR", "MEM", "0051900111"), ("2024-25", "401766459", "2025-04-15", "GSW", "MEM", "0052400121"),
        ("2024-25", "401766462", "2025-04-18", "ATL", "MIA", "0052400201"), ("2025-26", "401866755", "2026-04-14", "CHA", "MIA", "0052500111")]


def real_frame(rows):
    return pd.DataFrame([dict(TEAM_ID=t, TEAM_ABBREVIATION=a, GAME_ID=g, GAME_DATE=d, MATCHUP=m, WL=wl, PTS=pts, PLUS_MINUS=pm)
                         for g, d, t, a, m, wl, pts, pm in rows])


class Cache:
    """An engine cache holding only the play-in logs above (the Mac, no upload)."""

    def __enter__(self):
        import savant_engine as E
        import process as P
        import registry as RG
        self.savant = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.savant, "cache"))
        for season, rows in PLAYIN.items():
            key = E._key("LeagueGameLog", dict(season=season, season_type_all_star="PlayIn", player_or_team_abbreviation="T"), 0)
            real_frame(rows).to_json(os.path.join(self.savant, "cache", key + ".json"))
        self.up = os.environ.pop("BCS_NBA_TABLES", None)
        self.mods, self.was = (RG, P), (RG.SAVANT, P.SAVANT)
        RG.SAVANT = P.SAVANT = self.savant
        return self

    def __exit__(self, *exc):
        (RG, P), (RG.SAVANT, P.SAVANT) = self.mods, self.was
        if self.up is not None:
            os.environ["BCS_NBA_TABLES"] = self.up


class B152(unittest.TestCase):
    def test_the_play_in_log_is_indexed(self):
        with Env() as env:
            _, P = env.mods
            ix = P.nba_game_index(SEASON)
        self.assertEqual(ix[("2027-04-14", "BOS")], ("0052600101", "PlayIn", "NYK"))

    def test_four_real_play_in_games_get_the_nbas_id(self):
        with Cache() as c:
            _, P = c.mods
            for season, gid, date, home, away, want in ESPN:
                for h, a in ((home, away), (away, home)):
                    g = [dict(gid=gid, date=date, home=h, away=a, stype=5)]
                    self.assertEqual(P.join_nba_ids(g, P.nba_game_index(season)), 1, (season, gid))
                    self.assertEqual(g[0]["nba_gid"], want, (season, gid))

    def test_a_regular_season_game_between_the_same_teams_keeps_its_own(self):
        with Env() as env:
            _, P = env.mods
            ix = P.nba_game_index(SEASON)
            g = [dict(gid="401", date="2026-10-20", home="NYK", away="BOS"), dict(gid="499", date="2027-04-14", home="BOS", away="NYK")]
            self.assertEqual(P.join_nba_ids(g, ix), 2)
        self.assertEqual([x["nba_gid"] for x in g], ["0022600001", "0052600101"])

    def test_the_processing_fingerprint_moves(self):
        import inspect
        import process as P
        self.assertIn('"PlayIn"', inspect.getsource(P.nba_game_index))
        self.assertIn("nba_game_index", inspect.getsource(P.parser_version))     # every season is processed again

    def test_the_data_room_note_says_play_in_games_carry_the_id(self):
        src = open(os.path.join(HERE, "..", "..", "dataroom", "analysis_tables.mjs")).read()
        self.assertNotIn("Play-in games have no nba_gid", src)
        self.assertIn("Play-in games carry nba_gid from 2019-20", src)


PI_LOG = [("0052600101", "2027-04-14", "BOS", "BOS vs. NYK", "W", 101, 3), ("0052600101", "2027-04-14", "NYK", "NYK @ BOS", "L", 98, -3)]
PI_ROWS = [["404", "0052600101", "2027-04-14", "PI", "BOS", True], ["404", "0052600101", "2027-04-14", "PI", "NYK", False]]


class GateB152(Gate):
    """The gate holds play-in (and playoff) games to their own logs where the refresh found them (other_logs)."""

    def check(self, games=GOOD + PI_ROWS, stints=SGOOD + [["404", "0052600101", 1]], log=True, required=True, others=True):
        return __import__("refresh_live").nba_gids_check(table(games, GCOLS), table(stints, SCOLS), log_frame(ROWS) if log else None,
                                                    required, {"PI": log_frame(PI_LOG)} if others else {})

    def test_a_play_in_game_without_its_id_fails(self):
        g = self.edit(self.edit(GOOD + PI_ROWS, 6, "nba_gid", None), 7, "nba_gid", None)
        p = self.check(g, stints=SGOOD + [["404", None, 1]])[0]
        self.assertIn("1 play-in game(s) through 2027-04-14 without the NBA's id: 2027-04-14 404", " ".join(p))
        self.assertEqual(self.check(g, stints=SGOOD + [["404", None, 1]], others=False)[0], [], "no play-in log yet: not required")

    def test_another_games_id_on_a_play_in_game_fails(self):
        g = self.edit(self.edit(GOOD + PI_ROWS, 6, "nba_gid", "0052600102"), 7, "nba_gid", "0052600102")
        p = " ".join(self.check(g, stints=SGOOD + [["404", "0052600102", 1]])[0])
        self.assertIn("play-in id(s) that are another game in the NBA's log: 0052600102 on 2027-04-14 BOS/NYK is not in the NBA's log", p)

    def test_the_same_days_other_play_in_game_fails(self):
        log = PI_LOG + [("0052600102", "2027-04-14", "DEN", "DEN vs. IND", "W", 110, 6), ("0052600102", "2027-04-14", "IND", "IND @ DEN", "L", 104, -6)]
        g = self.edit(self.edit(GOOD + PI_ROWS, 6, "nba_gid", "0052600102"), 7, "nba_gid", "0052600102")
        p = __import__("refresh_live").nba_gids_check(table(g, GCOLS), table(SGOOD + [["404", "0052600102", 1]], SCOLS), log_frame(ROWS), True,
                                                      {"PI": log_frame(log)})[0]
        self.assertIn("0052600102 on 2027-04-14 BOS/NYK is 2027-04-14 DEN/IND in the NBA's log", " ".join(p))

    def test_a_play_in_game_after_the_log_is_not_held_to_it(self):
        g = GOOD + PI_ROWS + [["405", None, "2027-04-16", "PI", "NYK", True], ["405", None, "2027-04-16", "PI", "DEN", False]]
        self.assertEqual(self.check(g, stints=SGOOD + [["404", "0052600101", 1], ["405", None, 1]]), ([], []))

    def test_a_playoff_log_holds_playoff_games(self):
        po = [("0042600101", "2027-04-20", "BOS", "BOS vs. NYK", "W", 99, 1), ("0042600101", "2027-04-20", "NYK", "NYK @ BOS", "L", 98, -1)]
        g = GOOD + [["406", None, "2027-04-20", "PO", "BOS", True], ["406", None, "2027-04-20", "PO", "NYK", False]]
        p = __import__("refresh_live").nba_gids_check(table(g, GCOLS), table(SGOOD + [["406", None, 1]], SCOLS), log_frame(ROWS), True,
                                                      {"PO": log_frame(po)})[0]
        self.assertIn("1 playoff game(s) through 2027-04-20 without the NBA's id: 2027-04-20 406", " ".join(p))

    def test_other_logs_reads_the_upload_and_the_cache(self):
        import refresh_live as RL
        import savant_engine as E
        with Env() as env:
            m = os.path.join(env.upload, "manifest.json")
            self.assertEqual(RL.other_logs(SEASON), {}, "the manifest names no play-in log")
            pkey = E._key("LeagueGameLog", dict(season=SEASON, season_type_all_star="PlayIn", player_or_team_abbreviation="T"), 0)
            man = json.load(open(m))
            man["game_log"]["PlayIn"] = {"key": pkey, "games": 1, "through": "2027-04-14"}
            json.dump(man, open(m, "w"))
            got = RL.other_logs(SEASON)
            self.assertEqual((sorted(got), len(got["PI"])), (["PI"], 2))
            self.assertEqual(RL.other_logs("2025-26"), {}, "an upload of another season")
        with Cache():
            got = RL.other_logs("2024-25")
            self.assertEqual((sorted(got), len(got["PI"])), (["PI"], 4))

    def test_the_refresh_passes_them_to_the_gate(self):
        import inspect
        import refresh_live as RL
        src = inspect.getsource(RL.check_data_room)
        self.assertIn("others = other_logs(season)", src)
        self.assertIn('f"{season}.json.gz"), log_df, required, others)', src)


if __name__ == "__main__":
    unittest.main(verbosity=1)
