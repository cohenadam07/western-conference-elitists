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


class ThePagesDisagree(unittest.TestCase):
    """B337: Duke's 1991-92 is 38-2 on its list of seasons and 34-2 on its program article and in Mike Krzyzewski's own."""
    LIST, ARTICLE = "List of Duke Blue Devils men's basketball seasons", "Duke Blue Devils men's basketball"

    def pages(self, own="34–2"):
        page = lambda rec: "{{CBB Yearly Record Start|type=team}}\n" + entry("1991–92", "[[Mike Krzyzewski]]", rec) + "{{CBB Yearly Record End}}"
        return {self.LIST: page("38–2"), self.ARTICLE: page("34–2"),
                "Mike Krzyzewski": "{{Infobox college coach\n| name = Mike Krzyzewski\n| coach_years1 = 1980–2022\n| coach_team1 = [[Duke Blue Devils men's basketball|Duke]]\n}}\n"
                                   "{{CBB Yearly Record Start|type=coach}}\n" + entry("1991–92", "Duke", own) + "{{CBB Yearly Record End}}"}

    def read(self, pages):
        """programs.json and coaches.json from these pages, then load()'s rule on the row the registry has."""
        import registry as RG
        get = lambda t: {"requested": t, "resolved": t, "wikitext": pages[t]} if t in pages else None
        was = W.cached_title, W.program_article, W.season_titles
        W.cached_title, W.program_article, W.season_titles = get, lambda t: (self.ARTICLE, get(self.ARTICLE)), lambda: {}
        try:
            P = W.parse_programs({"150": dict(name="Duke", full="Duke Blue Devils")})
            BIO = W.parse_coaches(P)
        finally:
            W.cached_title, W.program_article, W.season_titles = was
        x = P["150"]["seasons"][0]
        reg = dict(coaches={"mike-krzyzewski": dict(id="mike-krzyzewski", name="Mike Krzyzewski", wiki="Mike Krzyzewski", wiki_url="own")},
                   seasons={"150|1991-92": [dict(name=x["coach"], coach="mike-krzyzewski", w=x["w"], l=x["l"], src=[x["source_url"]])]})
        self.assertEqual((x["w"], x["l"]), (38, 2))
        RG.article_tie(reg, BIO, P)
        return reg["seasons"]["150|1991-92"][0]

    def test_the_mans_own_article_breaks_the_tie(self):
        r = self.read(self.pages())
        self.assertEqual((r["w"], r["l"]), (34, 2))
        self.assertIn("own", r["src"])

    def test_an_article_that_backs_neither_page_moves_nothing(self):
        r = self.read(self.pages(own="35–2"))                  # made up
        self.assertEqual((r["w"], r["l"]), (38, 2))


class BlankRecords(unittest.TestCase):
    """B341: Boston College's real rows, the men's own season tables and the program's coach list."""
    TABLE = [["1969-70", "Boston College", 11, 13], ["1970-71", "Boston College", 15, 11]]

    def run_(self, table=None, line=(26, 24), stints=None, rows=1):
        import registry as RG
        n = "Boston College"
        bio = {"Chuck Daly": dict(resolved_title="Chuck Daly", source_url="own", records=table or self.TABLE,
                                  stints=stints or [dict(team=n, team_title=None, role="head", **{"from": 1969, "to": 1971})])}
        P = {"103": dict(article="Boston College Eagles men's basketball", coach_list=[dict(coach="Chuck Daly", w=line[0], l=line[1])] if line else [])}
        row = lambda: dict(name="Chuck Daly", coach="chuck-daly", w=None, l=None, src=["list"], sources=["program"])
        reg = dict(coaches={"chuck-daly": dict(id="chuck-daly", name="Chuck Daly", wiki="Chuck Daly")}, names={"103": dict(name=n, full="Boston College Eagles")},
                   seasons={"103|1969-70": [row() for _ in range(rows)], "103|1970-71": [row()]})
        RG.article_blanks(reg, bio, P)
        return [(r[0]["w"], r[0]["l"]) for _, r in sorted(reg["seasons"].items())], reg

    def test_his_own_table_fills_them(self):
        got, reg = self.run_()
        self.assertEqual(got, [(11, 13), (15, 11)])
        self.assertEqual((reg["seasons"]["103|1969-70"][0]["src"], reg["seasons"]["103|1969-70"][0]["record_by"]), (["list", "own"], "article"))
        self.assertEqual(self.run_(line=None)[0], [(11, 13), (15, 11)])

    def test_the_coach_list_disagrees(self):                                                 # made-up totals
        for line in ((27, 24), (20, 30)):
            self.assertEqual(self.run_(line=line)[0], [(None, None)] * 2, line)

    def test_what_is_left_blank(self):                                                       # made up: two men, two schools, part of a season
        self.assertEqual(self.run_(rows=2, line=None)[0], [(None, None), (15, 11)])
        two = [dict(team=t, team_title=None, role="head", **{"from": 1969, "to": 1971}) for t in ("Boston College", "Penn")]
        self.assertEqual(self.run_(stints=two)[0], [(None, None)] * 2)
        self.assertEqual(self.run_(table=[["1969-70", "Boston College", 2, 1], self.TABLE[1]], line=None)[0], [(None, None), (15, 11)])


if __name__ == "__main__":
    unittest.main()
