"""The Dec 21 2026 rebuild of the Mac's registry: what its first try got wrong. Rows are the registry's and
programs.json's real ones unless a comment says made up."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402
import wiki as W  # noqa: E402

KU = "https://en.wikipedia.org/wiki/List_of_Kansas_Jayhawks_men's_basketball_seasons"


def reg(coaches, seasons):
    return dict(coaches={i: dict(id=i, name=n, wiki=t, teams=[]) for i, n, t in coaches},
                seasons={k: [dict(coach=i, name=n) for i, n in rows] for k, rows in seasons.items()})


class ReadParts(unittest.TestCase):
    """A shared line whose parts the parse read: Kansas's 2022-23 read 28-8 for Bill Self and lost Norm Roberts."""

    def kansas(self, self_w=24):
        r = {"coaches": {"bill-self": dict(name="Bill Self", wiki="Bill Self", teams=["198"]),
                         "norm-roberts": dict(name="Norm Roberts", wiki="Norm Roberts", teams=["2599"])},
             "seasons": {"2305|2022-23": [dict(name="Bill Self", coach="bill-self", w=28, l=8, src=[KU], sources=["espn", "infobox", "program", "yearly"],
                                               games=["2022-11-07", "2023-03-18", 36, 28, 8])]}}
        x = dict(season="2022-23", record_text="4–0 24–8", split=True, source_url=KU, how="yearly_record")
        p = {"2305": {"seasons": [dict(x, coach="Norm Roberts", coach_title="Norm Roberts", w=4, l=0, interim=True),
                                  dict(x, coach="Bill Self", coach_title=None, w=self_w, l=8, interim=False)]}}
        return r, p

    def test_each_man_keeps_his_part(self):
        r, p = self.kansas()
        self.assertEqual(RG.shared_lines(r, p), [("2305|2022-23", [("norm-roberts", 4, 0), ("bill-self", 24, 8)])])

    def test_records_that_do_not_add_up_to_the_games_are_left(self):
        r, p = self.kansas(self_w=23)                                       # made up
        self.assertEqual(RG.shared_lines(r, p), [])


    def test_games_already_cut_at_his_record_stay(self):
        # Purdue Fort Wayne's real 2004-05: the running record is Noll's 3-13 after 16 games
        r = {"coaches": {"doug-noll": dict(name="Doug Noll", teams=["2870"]), "joe-pechota": dict(name="Joe Pechota", teams=["2870"])},
             "seasons": {"2870|2004-05": [dict(name="Doug Noll", coach="doug-noll", w=3, l=13, games=["2004-11-11", "2005-01-10", 16, 3, 13], split=True),
                                          dict(name="Joe Pechota", coach="joe-pechota", w=4, l=9, games=["2005-01-15", "2005-03-05", 13, 4, 9], split=True)]}}
        x = dict(season="2004-05", record_text="7–22", split=True, source_url="u", how="yearly_record")
        p = {"2870": {"seasons": [dict(x, coach="Doug Noll", w=3, l=13), dict(x, coach="Joe Pechota", w=4, l=9)]}}
        self.assertEqual(RG.shared_lines(r, p), [])
        self.assertNotIn("listed_record", r["seasons"]["2870|2004-05"][0])


class Cut(unittest.TestCase):
    """Made-up games in a real shape: Boeheim's suspension fell in the middle of Syracuse's 2015-16."""

    def games(self, s):
        return [(f"2015-12-{i + 1:02d}", str(i), c == "W") for i, c in enumerate(s)]

    def test_the_first_man_did_not_coach_the_first_stretch(self):
        gl, rows = self.games("WWWLLLLWWW"), [dict(w=6, l=0), dict(w=0, l=4)]
        self.assertIsNone(RG.running_cut(gl, rows[0]))
        self.assertTrue(RG.all_games(gl, rows))

    def test_a_change_midway_is_cut_at_his_record(self):
        gl, rows = self.games("WWLWLLLL"), [dict(w=3, l=1), dict(w=0, l=4)]
        self.assertEqual(RG.running_cut(gl, rows[0]), 4)

    def test_games_espn_lacks_prove_nothing(self):
        gl, rows = self.games("WWLLLL"), [dict(w=3, l=0), dict(w=0, l=4)]
        self.assertIsNone(RG.running_cut(gl, rows[0]))
        self.assertFalse(RG.all_games(gl, rows))


class Renamed(unittest.TestCase):
    def test_a_newly_linked_man_keeps_his_old_address(self):
        old = reg([("hank-plona-98", "Hank Plona", None)], {"98|2024-25": [("hank-plona-98", "Hank Plona")], "98|2025-26": [("hank-plona-98", "Hank Plona")]})
        new = reg([("hank-plona", "Hank Plona", "Hank Plona")], {"98|2024-25": [("hank-plona", "Hank Plona")], "98|2025-26": [("hank-plona", "Hank Plona")]})
        new["renamed"] = RG.renamed_ids(old, new)
        self.assertEqual(new["renamed"], {"hank-plona-98": "hank-plona"})
        self.assertEqual(RG.renames(new), {"hank-plona-98": "hank-plona"})

    def test_another_man_in_his_seasons_is_not_him(self):
        old = reg([("college-98", "College", None)], {"98|1922-23": [("college-98", "College")]})
        new = reg([("e-a-diddle", "E. A. Diddle", "E. A. Diddle")], {"98|1922-23": [("e-a-diddle", "E. A. Diddle")]})
        self.assertEqual(RG.renamed_ids(old, new), {})

    def test_seasons_that_went_to_two_ids_are_left(self):
        old = reg([("a-b", "A Man", None)], {"1|2001-02": [("a-b", "A Man")], "2|2002-03": [("a-b", "A Man")]})       # made up
        new = reg([("x", "A Man", None), ("y", "A Man", None)], {"1|2001-02": [("x", "A Man")], "2|2002-03": [("y", "A Man")]})
        self.assertEqual(RG.renamed_ids(old, new), {})

    def test_the_last_builds_renames_carry_on(self):
        old = reg([("hank-plona", "Hank Plona", "Hank Plona")], {"98|2024-25": [("hank-plona", "Hank Plona")]})
        new = reg([("hank-plona-basketball", "Hank Plona", "Hank Plona (basketball)")], {"98|2024-25": [("hank-plona-basketball", "Hank Plona")]})   # made up
        self.assertEqual(RG.renamed_ids(old, new, {"hank-plona-98": "hank-plona"}),
                         {"hank-plona": "hank-plona-basketball", "hank-plona-98": "hank-plona-basketball"})


class LinkedSeason(unittest.TestCase):
    # the first rows of Oklahoma's real season list, columns the test does not need left out
    WT = ("{| class=\"wikitable\"\n! Season !! Head coach !! Wins !! Losses\n|-\n"
          "! [[1907–08 Oklahoma Sooners men's basketball team|1908–09]]\n| [[David Hall (runner)|David C. Hall]]\n| 4\n| 3\n|-\n"
          "! [[1908–09 Oklahoma Sooners men's basketball team|1908–09]]\n| [[Bennie Owen]]\n| 3\n| 3\n|-\n"
          "! [[1909–10 Oklahoma Sooners men's basketball team|1909–10]]\n| [[Bennie Owen]]\n| 8\n| 0\n|}")

    def rows(self, wt):
        return [(r["season"], r["coach"], r["w"], r["l"]) for r in W.parse_tables(wt, "u")[0]]

    def test_a_label_typed_twice_goes_by_its_link(self):
        self.assertEqual(self.rows(self.WT), [("1907-08", "David C. Hall", 4, 3), ("1908-09", "Bennie Owen", 3, 3), ("1909-10", "Bennie Owen", 8, 0)])
        self.assertNotIn("link", W.parse_tables(self.WT, "u")[0][0])

    def test_a_label_typed_once_stands_whatever_it_links(self):
        wt = self.WT.replace("[[1908–09 Oklahoma Sooners men's basketball team|1908–09]]", "[[1908–09 Oklahoma Sooners men's basketball team|1910–11]]")   # made up
        self.assertEqual([r[0] for r in self.rows(wt)], ["1908-09", "1910-11", "1909-10"])


class NameParts(unittest.TestCase):
    # Purdue Fort Wayne's real 2004-05 entry
    WT = ("{{CBB Yearly Record Entry\n| championship = \n| season       = 2004–05\n| name         = Doug Noll (3–13)<br>[[Joe Pechota]] (4–9)\n"
          "| overall      = 7–22\n| conference   = \n}}")

    def rows(self, wt):
        return [(r["coach"], r["w"], r["l"]) for r in W.parse_yearly(wt, "u")]

    def test_each_man_takes_the_part_after_his_name(self):
        self.assertEqual(self.rows(self.WT), [("Doug Noll", 3, 13), ("Joe Pechota", 4, 9)])

    def test_parts_that_do_not_add_up_stay_blank(self):
        self.assertEqual(self.rows(self.WT.replace("7–22", "8–22")), [("Doug Noll", None, None), ("Joe Pechota", None, None)])     # made up


if __name__ == "__main__":
    unittest.main()
