"""B110, B111: coaches the registry lacks for the season in progress, from changes.json."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import changes as CH  # noqa: E402


def reg(rows):
    return dict(coaches={"old": dict(id="old", name="Old Coach", teams=["1"])}, seasons=rows)


class Changes(unittest.TestCase):
    def test_mid_season_change_keeps_the_first_man_and_adds_the_second(self):
        r = reg({"1|2026-27": [dict(coach="old", name="Old Coach")]})
        cuts = CH.apply(r, [dict(team="1", season="2026-27", coach="new", name="New Coach", interim=True, before="old", after_games=7, record_before=[4, 3], why="x", src=["u"])])
        self.assertEqual([x["coach"] for x in r["seasons"]["1|2026-27"]], ["old", "new"])
        self.assertTrue(all(x["split"] for x in r["seasons"]["1|2026-27"]))
        self.assertIn("new", r["coaches"])
        self.assertEqual(list(cuts), [("1", "2026-27")])

    def test_a_team_with_no_row_gets_its_coach(self):
        r = reg({})
        CH.apply(r, [dict(team="2", season="2026-27", coach="n", name="N", why="x", src=["u"])])
        self.assertEqual(r["seasons"]["2|2026-27"][0]["coach"], "n")

    def test_the_registry_wins_once_it_names_him(self):
        r = reg({"1|2026-27": [dict(coach="old", name="Old Coach")]})
        self.assertEqual(CH.apply(r, [dict(team="1", season="2026-27", coach="old", name="Old Coach", why="x", src=["u"])]), {})

    def test_a_wrong_earlier_coach_is_an_error_not_a_guess(self):
        r = reg({"1|2026-27": [dict(coach="old", name="Old Coach")]})
        with self.assertRaises(ValueError):
            CH.apply(r, [dict(team="1", season="2026-27", coach="new", name="N", before="someone", after_games=1, why="x", src=["u"])])

    def test_every_row_names_a_source(self):
        for ch in CH.load():
            self.assertTrue(ch["src"] and all(u.startswith("https://") for u in ch["src"]), ch)
            self.assertTrue(ch["why"])
            if ch.get("before"):
                self.assertEqual(len(ch["record_before"]), 2)
                self.assertEqual(sum(ch["record_before"]), ch["after_games"])


if __name__ == "__main__":
    unittest.main()
