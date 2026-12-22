"""B199: a season two men coached, each man's part on one season-list line. Rows and lines are the Mac registry's
and programs.json's real ones (Dec 2026) unless a comment says made up."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402

DUKE = "https://en.wikipedia.org/wiki/List_of_Duke_Blue_Devils_men's_basketball_seasons"
KU = "https://en.wikipedia.org/wiki/List_of_Kansas_Jayhawks_men's_basketball_seasons"
KU_2223 = "https://en.wikipedia.org/wiki/2022%E2%80%9323_Kansas_Jayhawks_men's_basketball_team"


def line(season, coach, title, text, url, interim=False):
    return dict(season=season, coach=coach, coach_title=title, w=None, l=None, interim=interim, record_text=text, split=True, source_url=url, how="yearly_record")


class SharedLines(unittest.TestCase):
    def duke(self):
        reg = {"coaches": {"mike-krzyzewski": dict(name="Mike Krzyzewski", wiki="Mike Krzyzewski", teams=["150", "349"]),
                           "pete-gaudet-150": dict(name="Pete Gaudet", wiki=None, teams=["150"])},
               "seasons": {"150|1994-95": [dict(name="Mike Krzyzewski", coach="mike-krzyzewski", w=None, l=None, src=[DUKE], sources=["program", "yearly"]),
                                           dict(name="Pete Gaudet", coach="pete-gaudet-150", w=None, l=None, src=[DUKE], sources=["program", "yearly"])]}}
        progs = {"150": {"seasons": [line("1994-95", "Mike Krzyzewski", None, "9–3 4–15", DUKE),
                                     line("1994-95", "Pete Gaudet", None, "9–3 4–15", DUKE)]}}
        return reg, progs

    def kansas(self):
        reg = {"coaches": {"bill-self": dict(name="Bill Self", wiki="Bill Self", teams=["198"]),
                           "norm-roberts": dict(name="Norm Roberts", wiki="Norm Roberts", teams=["2599"])},
               "seasons": {"2305|2022-23": [dict(name="Bill Self", coach="bill-self", w=28, l=8, src=[KU_2223, KU], sources=["espn", "infobox", "program", "yearly"],
                                                 games=["2022-11-07", "2023-03-18", 36, 28, 8])]}}
        progs = {"2305": {"seasons": [line("2022-23", "Norm Roberts", "Norm Roberts", "4–0 24–8", KU, interim=True),
                                      line("2022-23", "Bill Self", None, "4–0 24–8", KU)]}}
        return reg, progs

    def test_each_man_takes_his_part(self):
        reg, progs = self.duke()
        self.assertEqual(RG.shared_lines(reg, progs), [("150|1994-95", [("mike-krzyzewski", 9, 3), ("pete-gaudet-150", 4, 15)])])
        k, g = reg["seasons"]["150|1994-95"]
        self.assertEqual((k["w"], k["l"], g["w"], g["l"]), (9, 3, 4, 15))

    def test_the_interim_gets_a_row_by_his_article(self):
        reg, progs = self.kansas()
        self.assertEqual(RG.shared_lines(reg, progs), [("2305|2022-23", [("norm-roberts", 4, 0), ("bill-self", 24, 8)])])
        self_, roberts = reg["seasons"]["2305|2022-23"]
        self.assertEqual((self_["w"], self_["l"], self_["listed_record"]), (24, 8, True))
        self.assertEqual(self_["games"][2:], [36, 28, 8])                                    # the games stay
        self.assertEqual((roberts["coach"], roberts["w"], roberts["l"], roberts["interim"]), ("norm-roberts", 4, 0, True))
        self.assertIn("2305", reg["coaches"]["norm-roberts"]["teams"])

    def test_parts_that_do_not_add_up_to_the_games_are_left(self):
        reg, progs = self.kansas()
        for x in progs["2305"]["seasons"]:
            x["record_text"] = "4–0 23–8"                                                  # a made-up line
        self.assertEqual(RG.shared_lines(reg, progs), [])
        self.assertEqual(len(reg["seasons"]["2305|2022-23"]), 1)

    def test_another_man_in_the_season_leaves_it(self):
        reg, progs = self.duke()
        reg["seasons"]["150|1994-95"].append(dict(name="A Third Man", coach="a-third-man", w=None, l=None, src=[DUKE]))   # made up
        self.assertEqual(RG.shared_lines(reg, progs), [])

    def test_records_and_men_must_be_as_many(self):
        reg, progs = self.duke()
        for x in progs["150"]["seasons"]:
            x["record_text"] = "13–18"                                                     # a made-up line with one record
        self.assertEqual(RG.shared_lines(reg, progs), [])


class SharedLineParse(unittest.TestCase):
    # Duke's real 1994-95 lines: the season list's, and the program article's own table
    LIST = ("{{CBB Yearly Record Entry\n| championship =\n| season = [[1994–95 Duke Blue Devils men's basketball team|1994–95]]\n"
            "| name = Mike Krzyzewski<br>Pete Gaudet\n| overall = 9–3<br>4–15\n| conference = 0–1<br>2–13\n| confstanding = 9th\n"
            "| postseason = —\n| ranking = no\n| ranking2 =no\n}}")
    ARTICLE = ("{{CBB Yearly Record Entry\n| championship = \n| season = [[1994–95 Duke Blue Devils men's basketball team|1994–95]]\n"
               "| name = Mike Krzyzewski<br />[[Pete Gaudet]]\n| overall = Mike K. 9–3<br />Pete G. 4–15\n| conference = 2–14\n"
               "| confstanding = 9th\n| postseason = —\n| ranking = no\n| ranking2 =no\n}}")

    def setUp(self):
        import wiki
        self.W = wiki

    def rows(self, wt):
        return [(r["season"], r["coach"], r["w"], r["l"]) for r in self.W.parse_yearly(wt, "u")]

    def test_each_man_reads_his_part(self):
        want = [("1994-95", "Mike Krzyzewski", 9, 3), ("1994-95", "Pete Gaudet", 4, 15)]
        self.assertEqual(self.rows(self.LIST), want)
        self.assertEqual(self.rows(self.ARTICLE), want)

    def test_one_record_for_two_men_stays_blank(self):
        # Wisconsin's real 2015-16 line gives the season's 22-13 once, for Bo Ryan and Greg Gard together
        wt = ("{{CBB Yearly Record Entry\n| championship = no\n| season = [[2015–16 Wisconsin Badgers men's basketball team|2015–16]]\n"
              "| name = Bo Ryan<br>Greg Gard\n| overall = 22–13{{ref label|B|Note B}}\n| conference = 12–6\n| confstanding = T–3rd\n}}")
        self.assertEqual(self.rows(wt), [("2015-16", "Bo Ryan", None, None), ("2015-16", "Greg Gard", None, None)])


if __name__ == "__main__":
    unittest.main()
