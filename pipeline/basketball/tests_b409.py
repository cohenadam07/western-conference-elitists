"""B409: 39 rows of the Data Room's nba.player_game_onoff had no player id, 10 men in 39 games.

Nine played only in a season's playoffs (Ty Lawson, Washington 2018; Tracy McGrady, San Antonio 2013). The cards are
the regular season's, so no matching rule could reach them; seed/espn_playoff_only.json lists each with why the NBA
id is his. The tenth is Manu Ginobili, whom ESPN's plays call "Emanuel Ginobili" under a second id in two games of
November 2005 (espn_tables._PLAY_NAMES).

    python3 pipeline/basketball/tests_b409.py
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_alias as EA  # noqa: E402
import espn_tables as T  # noqa: E402
import gamefile as GF  # noqa: E402


def espn(gid):
    return json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", "espn", f"{gid}.json.gz"), "rt"))


class PlayoffOnly(unittest.TestCase):
    def test_ty_lawson_2018(self):
        idmap, unmapped = EA.playoff_only("2017-18", {"1": 5}, {"4000": "Ty Lawson", "9": "Somebody Else"})
        self.assertEqual(idmap, {"1": 5, "4000": 201951})
        self.assertEqual(unmapped, {"9": "Somebody Else"})

    def test_only_in_the_season_listed(self):
        self.assertEqual(EA.playoff_only("2018-19", {}, {"4000": "Ty Lawson"}), ({}, {"4000": "Ty Lawson"}))

    def test_a_match_the_rules_made_is_kept(self):
        self.assertEqual(EA.playoff_only("2017-18", {"4000": 7}, {}), ({"4000": 7}, {}))

    def test_an_nba_id_another_man_has_is_not_given_twice(self):
        got = EA.playoff_only("2017-18", {"1": 201951}, {"4000": "Ty Lawson"})
        self.assertEqual(got, ({"1": 201951}, {"4000": "Ty Lawson"}))

    def test_a_missing_file_changes_nothing_and_a_broken_one_raises(self):
        self.assertEqual(EA.playoff_only("2017-18", {}, {"4000": "x"}, "/nonexistent.json"), ({}, {"4000": "x"}))
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
            fh.write('{"2017-18": {')
            fh.flush()
            with self.assertRaises(ValueError):
                EA.playoff_only("2017-18", {}, {"4000": "x"}, fh.name)

    def test_the_file(self):
        d = {k: v for k, v in json.load(open(EA.PLAYOFF_PATH)).items() if not k.startswith("_")}
        self.assertEqual(sum(len(v) for v in d.values()), 9)
        self.assertEqual(sum(m["playoff_games"] for v in d.values() for m in v.values()), 37)     # and Ginobili's 2 make the 39
        for season, men in d.items():
            self.assertEqual(len({m["nba"] for m in men.values()}), len(men), season)
            for e, m in men.items():
                self.assertTrue(e.isdigit() and isinstance(m["nba"], int) and m["evidence"], (season, e))

    def test_none_has_a_card_that_season(self):
        # a man who gets a card is the cards' to match, and his line here should go
        cards = json.load(open(os.path.join(HERE, "..", "..", "public", "savant-data.json")))["data"]
        for season, men in json.load(open(EA.PLAYOFF_PATH)).items():
            if season.startswith("_"):
                continue
            on = {p["id"] for p in cards[season]["players"]}
            self.assertEqual([m["nba_name"] for m in men.values() if m["nba"] in on], [], season)

    def test_process_uses_it(self):
        src = open(os.path.join(HERE, "coaching", "process.py")).read()
        self.assertIn("EA.playoff_only(season, idmap, unmapped)", src)


class SecondId(unittest.TestCase):
    def test_ginobili_nov_17_2005(self):
        e = espn("251117024")                    # HOU at SAS: 272 in the box, 2903 in the plays
        self.assertEqual(T.aliases(e), {"2903": "272"})
        g = GF.game(e)
        self.assertNotIn("2903", g["players"])
        self.assertAlmostEqual(g["players"]["272"]["sec"] / 60, 33, delta=1)     # box 33; was 12.0 under his own id
        self.assertFalse(any("2903" in s[3] + s[4] for s in g["stints"]))

    def test_only_where_his_own_id_is_in_the_box(self):
        e = espn("251117024")
        e["players"] = [b for b in e["players"] if b["eid"] != "272"]
        self.assertEqual(T.aliases(e), {})

    def test_the_substitutions_that_name_him_with_no_id(self):
        # "Emanuel Ginobili enters the game for Melvin Sanders" carries only Sanders's id
        e = espn("251117024")
        p = next(p for p in e["plays"] if (p.get("text") or "").startswith("Emanuel Ginobili enters the game for Melvin"))
        self.assertEqual(len(p["ath"]), 1)
        self.assertEqual(T._sub_ids(p, T._roster(e), T.aliases(e))[0], "272")


if __name__ == "__main__":
    unittest.main()
