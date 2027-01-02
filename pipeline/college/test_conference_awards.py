"""The rules that keep a doubtful list of conference awards off the page (conference_awards.py), each on made-up men."""
import unittest

import conference_awards as A

MEN = [(str(i), n, "1") for i, n in enumerate(["Al Adams", "Bo Baker", "Cy Cole", "Di Dunn", "Ed Ellis", "Flo Fox", "J.R. Lynch", "José Pérez"])]


class Rules(unittest.TestCase):
    def setUp(self):
        A.TEAM.clear(); A.TEAM["1"] = ["duke"]; A.FUZZ.clear(); A.SCHOOLS.clear()

    def test_a_list_without_its_own_winner_is_left_out(self):
        got = {"t1": ["0", "1", "2", "3", "4"], "def": ["1", "2", "3", "4", "5"], "dpoy": ["0"]}
        g, why = A.settle(got, ["0"])
        self.assertEqual((sorted(g), why), (["dpoy", "t1"], ["def: without the dpoy"]))
        g, why = A.settle(got, ["5"])
        self.assertNotIn("t1", g); self.assertIn("t1: without the Player of the Year", why)

    def test_an_article_with_another_player_of_the_year_is_left_out_whole(self):
        g, why = A.settle({"poy": ["1"], "t1": ["0", "1", "2", "3", "4"], "foy": ["3"]}, ["0"])
        self.assertEqual(g, {}); self.assertEqual(len(why), 1)

    def test_the_better_of_two_places_and_short_lists(self):
        g, why = A.settle({"t1": ["0", "1", "2", "3"], "t2": ["3", "4", "5", "6"], "fr": ["1", "2", "3"]}, [])
        self.assertEqual(g, {"t1": ["0", "1", "2", "3"], "t2": ["4", "5", "6"]}); self.assertEqual(why, ["fr: only 3"])

    def test_a_book_list_with_two_strangers_is_misread(self):
        L = ["Al Adams (Duke)", "Bo Baker (Duke)", "Cy Cole (Duke)", "Di Dunn (Duke)"]
        got, miss = A.read_book("2020-21", "2", {"t1": L + ["Zed Zulu (Duke)"], "t2": L + ["Zed Zulu (Duke)", "Yan Young (Duke)"]}, MEN)
        self.assertEqual(got, {"t1": ["0", "1", "2", "3"]}); self.assertEqual(len(miss), 3)

    def test_names(self):
        self.assertEqual([A.find(x, MEN)[0][0][0] for x in ("JR Lynch, G, Duke", "Jose Perez (Duke)", "Al Adams Jr.")], ["6", "7", "0"])
        self.assertIsNone(A.find("Duke", MEN)[0]); self.assertEqual(A.find("Al Baker", MEN)[0], [])

    def test_a_table_copied_from_another_season_is_left_out(self):
        row = lambda *n: "{| class=\"wikitable\"\n! Award !! Recipients\n|-\n| First Team || " + "<br />".join(n) + "\n|}"
        x = "==All-conference teams==\n" + row("Al Adams", "Bo Baker", "Cy Cole", "Old Otter", "Ned Nash")
        near = [("90", "Old Otter", "1"), ("91", "Ned Nash", "1")]
        self.assertEqual(A.read("2020-21", "2", x, MEN, near)[0], {})
        got, miss = A.read("2020-21", "2", "==All-conference teams==\n" + row("Al Adams", "Bo Baker", "Cy Cole", "Di Dunn", "Ed Ellis"), MEN, near)
        self.assertEqual((got, miss), ({"t1": ["0", "1", "2", "3", "4"]}, []))


if __name__ == "__main__":
    unittest.main()
