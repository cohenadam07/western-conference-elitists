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


class DashesWrittenAsEntities(unittest.TestCase):
    """B171: William & Mary's, Army's, DePaul's, George Mason's and Loyola Maryland's lists write "&ndash;"."""

    def test_the_season_and_record_are_read(self):
        # William & Mary: "season = [[2009-10 … team|2009&ndash;2010]] | name = Tony Shaver | overall = 22&ndash;11";
        # read as 2008-09 (the bare year 2009) with no record
        r = yearly(entry("2009&ndash;2010", "Tony Shaver", "22&ndash;11"))
        self.assertEqual([(x["season"], x["w"], x["l"]) for x in r], [("2009-10", 22, 11)])
        self.assertNotIn("unconfirmed", r[0])

    def test_a_two_man_season_is_two_men(self):
        # Loyola Maryland 1992-93 read as "Tom Schneider (1&ndash" and "10)/Joe Boylan (1&ndash"
        r = yearly(entry("1992&ndash;93", "Tom Schneider (1&ndash;10)/Joe Boylan (1&ndash;15)", "2&ndash;25"))
        self.assertEqual(sorted(x["coach"] for x in r), ["Joe Boylan", "Tom Schneider"])
        self.assertEqual([(x["season"], x["w"], x["l"]) for x in r], [("1992-93", 1, 10), ("1992-93", 1, 15)])     # each man's own part, 2-25 in all

    def test_life_years_in_a_one_man_cell_stay(self):
        self.assertEqual(W._people('Henry "Pete" Shands (1899–1983)')[0][0], 'Henry "Pete" Shands (1899–1983)')


if __name__ == "__main__":
    unittest.main()
