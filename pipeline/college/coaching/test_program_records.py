"""B170: a season's record on a program's list is that season's, once: not a tenure's, not two seasons', not the
same season counted twice. The cases are the articles' own lines (the Mac's cache, Dec 20 2026)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wiki as W  # noqa: E402

SRC = "https://en.wikipedia.org/wiki/x"


def entry(season, name, overall):
    return f"{{{{CBB Yearly Record Entry\n | season = {season}\n | name = {name}\n | overall = {overall}\n | conference =\n}}}}\n"


def yearly(*entries):
    return W.parse_yearly("{{CBB Yearly Record Start|type=team}}\n" + "".join(entries) + "{{CBB Yearly Record End}}", SRC, "Belmont Bruins")


class SeasonRecords(unittest.TestCase):
    def test_a_line_over_several_seasons_gives_no_season_a_record(self):
        # Belmont: "season = 1953–56 | name = [[Larry Striplin]] | overall = 58–42 (.580)", read as 1953-54 at 58-42
        r = yearly(entry("1953–56", "[[Larry Striplin]]", "58–42 (.580)"))
        self.assertEqual([(x["season"], x["coach"], x["w"], x["l"]) for x in r], [("1953-54", "Larry Striplin", None, None)])
        self.assertTrue(r[0]["unconfirmed"])

    def test_one_season_keeps_its_record(self):
        r = yearly(entry("1986–87", "[[Rick Byrd]]", "15–15"))
        self.assertEqual([(x["season"], x["w"], x["l"]) for x in r], [("1986-87", 15, 15)])
        self.assertNotIn("unconfirmed", r[0])

    def test_a_season_that_links_another_gives_no_record(self):
        # Old Dominion: the 2015-16 line shows "2014–15" (25-13) and the two read as Jeff Jones's 2014-15 at 52-20
        r = yearly(entry("[[2014–15 Old Dominion Monarchs men's basketball team|2014–15]]", "Jeff Jones", "27–7"),
                   entry("[[2015–16 Old Dominion Monarchs men's basketball team|2014–15]]", "Jeff Jones", "25–13"))
        self.assertEqual([(x["season"], x["w"], x["l"]) for x in W.one_row_per_coach(r)], [("2014-15", 27, 7)])

    def test_the_same_season_written_twice_counts_once(self):
        # Stony Brook repeats its 1968-69 entry (16-9); Florida State's 1971-72 is in two tables at 27-6
        r = yearly(entry("1968–69", "Herb Brown", "16–9"), entry("1968–69", "Herb Brown", "16–9"))
        self.assertEqual([(x["w"], x["l"]) for x in W.one_row_per_coach(r)], [(16, 9)])

    def test_the_halves_of_a_split_season_still_add_up(self):
        rows = [dict(season="1990-91", coach="A Coach", w=10, l=5), dict(season="1990-91", coach="A Coach", w=3, l=2)]
        self.assertEqual([(x["w"], x["l"]) for x in W.one_row_per_coach(rows)], [(13, 7)])

    def test_two_coaches_stay_two(self):
        rows = [dict(season="2013-14", coach="Pat Knight", w=3, l=22), dict(season="2013-14", coach="Tic Price", w=1, l=4)]
        self.assertEqual(len(W.one_row_per_coach(rows)), 2)

    def test_seasons_spanned(self):
        self.assertEqual([W.seasons_spanned(s) for s in ("2009–10", "1953–56", "1978–80", "1971–1972", "1999–2000", "1920", "")],
                         [1, 3, 2, 1, 1, None, None])


if __name__ == "__main__":
    unittest.main()
