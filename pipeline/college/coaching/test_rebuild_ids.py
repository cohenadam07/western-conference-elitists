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


def built(espn=None, bio=None, games=None, programs=None, infobox=None, names=None):
    """registry.build() over the given sources: espn_by_ts()'s, coaches.json's, season_games()'s, programs.json's and
    seasons.json's. -> its registry"""
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "wiki"))
        for f, x in (("programs", programs or {}), ("seasons", infobox or {}), ("coaches", bio or {})):
            with open(os.path.join(d, "wiki", f + ".json"), "w") as fh:
                json.dump(x, fh)
        new = dict(OUT=d, espn_by_ts=lambda: espn or {}, season_games=lambda: games or {}, team_names=lambda: names or {})
        was = {k: getattr(RG, k) for k in new}
        for k, v in new.items():
            setattr(RG, k, v)
        try:
            return RG.build(log=lambda m: None)[0]
        finally:
            for k, v in was.items():
                setattr(RG, k, v)


class McNeese(unittest.TestCase):
    """B334: McNeese's real 2023-24 results in order, ESPN's real lines, and Will Wade's own article."""
    RESULTS = "WWWWLWLWWWWWWWWWWWWWWLWWWWWWWWWWWL"
    NAMES = {"2377": dict(name="McNeese", full="McNeese Cowboys", abbr="MCN")}
    P = {"2377": dict(team="McNeese Cowboys", article="McNeese Cowboys basketball", seasons=[], coach_list=[])}
    BIO = {"Will Wade": dict(name="Will Wade", resolved_title="Will Wade", born=None, birthplace=None, source_url="https://en.wikipedia.org/wiki/Will_Wade",
                             stints=[{"team": "McNeese", "team_title": "McNeese Cowboys basketball", "role": "head", "from": 2023, "to": 2025}])}

    def line(self, cid, first, last, w, l):
        return dict(cid=cid, first=first, last=last, team="2377", w=w, l=l, born=None, birthplace=None, source="espn/" + cid)

    def rows(self, season, espn, results, bio=True):
        games = {season: {"2377": [(f"{i:03d}", str(i), c == "W") for i, c in enumerate(results)]}}
        r = built(espn={(season, "2377"): espn}, bio=self.BIO if bio else {}, games=games, programs=self.P, names=self.NAMES)
        return [(x["name"], (x["games"] or [])[2:]) for x in r["seasons"]["2377|" + season]], r

    def test_the_man_hired_after_the_season_did_not_coach_it(self):
        got, r = self.rows("2024-25", [self.line("5276738", "Bill", "Armstrong", 0, 0)], "W" * 28 + "L" * 7)
        self.assertEqual(got, [("Will Wade", [35, 28, 7])])

    def test_the_line_stands_when_nothing_else_names_a_coach(self):
        got, r = self.rows("2024-25", [self.line("5276738", "Bill", "Armstrong", 0, 0)], "W" * 28 + "L" * 7, bio=False)      # made up: no article
        self.assertEqual(got, [("Bill Armstrong", [35, 28, 7])])

    def test_the_season_in_progress_keeps_its_line(self):
        got, r = self.rows(RG.SEASONS[-1], [self.line("5276738", "Bill", "Armstrong", 0, 0)], "WL")                          # made-up games
        self.assertEqual(got, [("Bill Armstrong", [2, 1, 1])])

    def test_the_first_listed_man_can_have_come_second(self):
        got, r = self.rows("2023-24", [self.line("3032666", "Will", "Wade", 22, 2), self.line("5191073", "Brandon", "Chambers", 3, 2)], self.RESULTS)
        self.assertEqual(got, [("Brandon Chambers", []), ("Will Wade", [24, 22, 2])])
        # ten games without Wade, 8-2, and Chambers was 3-2: some were another man's, so none is put down to him
        self.assertEqual((r["seasons"]["2377|2023-24"][0]["w"], r["seasons"]["2377|2023-24"][0]["l"]), (3, 2))
        self.assertNotIn("2377", r["who"]["2023-24"].get("9", {}))
        self.assertTrue(any("another man had some" in x["why"] for x in r["review"]))
        self.assertEqual(r["who"]["2023-24"]["10"]["2377"], r["seasons"]["2377|2023-24"][1]["coach"])

    def test_no_exact_closing_stretch_stays_as_listed(self):
        got, r = self.rows("2023-24", [self.line("3032666", "Will", "Wade", 23, 1), self.line("5191073", "Brandon", "Chambers", 3, 2)], self.RESULTS)   # a made-up 23-1
        self.assertEqual([x[0] for x in got], ["Will Wade", "Brandon Chambers"])
        self.assertTrue(any("never equals" in x["why"] for x in r["review"]))


class SecondTenure(unittest.TestCase):
    """B339: a head stint Wikipedia does not link again. The stints and season tables are the men's own articles'."""
    P = {t: dict(team=n, article=a, seasons=[], coach_list=[]) for t, n, a in (("2464", "Northern Arizona Lumberjacks", "Northern Arizona Lumberjacks men's basketball"),
                                                                                ("2169", "Delaware State Hornets", "Delaware State Hornets men's basketball"),
                                                                                ("61", "Georgia Bulldogs", "Georgia Bulldogs basketball"))}
    NAMES = {"2464": dict(name="Northern Arizona", full="Northern Arizona Lumberjacks"), "2169": dict(name="Delaware State", full="Delaware State Hornets"),
             "61": dict(name="Georgia", full="Georgia Bulldogs")}

    def st(self, team, title, a, b, role="head", interim=False):
        return {"team": team, "team_title": title, "from": a, "to": b, "role": role, "interim": interim}

    def seasons(self, name, stints, records=(), games=None):
        bio = {name: dict(name=name, resolved_title=name, born=None, birthplace=None, source_url="own", stints=stints, records=[list(x) for x in records])}
        return built(bio=bio, games=games, programs=self.P, names=self.NAMES)

    def adras(self, **kw):
        return self.seasons("Mike Adras", [self.st("Northern Arizona (assistant)", "Northern Arizona Lumberjacks men's basketball", 1992, 1999, "assistant"),
                                           self.st("Northern Arizona", None, 1999, 2011)], **kw)

    def test_the_whole_tenure_is_his(self):
        r = self.adras()
        self.assertEqual((len(r["seasons"]), r["seasons"]["2464|2002-03"][0]["coach"], r["seasons"]["2464|2002-03"][0]["src"]), (12, "mike-adras", ["own"]))

    def test_a_season_his_own_table_leaves_out(self):
        r = self.adras(records=[("1999-00", "Northern Arizona", 20, 11), ("2001-02", "Northern Arizona", 14, 14)])        # a made-up table
        self.assertNotIn("2464|2000-01", r["seasons"])
        self.assertIn("2464|2001-02", r["seasons"])

    def test_a_role_the_parse_lost_and_an_interim_stint(self):
        stints = [self.st("Northern Arizona ()", None, 1999, 2011), self.st("Northern Arizona (interim HC)", None, 2011, 2012, interim=True)]     # made up
        self.assertEqual(self.seasons("Mike Adras", stints)["seasons"], {})

    def test_a_record_that_is_not_the_games_is_held(self):
        walker = [self.st("Delaware State (asst.)", "Delaware State Hornets men's basketball", 2000, 2013, "assistant"), self.st("Delaware State", None, 2016, 2018)]
        table = [("2016-17", "Delaware State", 10, 22), ("2017-18", "Delaware State", 3, 25)]
        gl = lambda w, l: {"2169": [(f"{i:03d}", str(i), i < w) for i in range(w + l)]}
        r = self.seasons("Keith Walker", walker, table, {"2016-17": gl(10, 22), "2017-18": gl(4, 28)})
        self.assertEqual(sorted(r["seasons"]), ["2169|2016-17"])
        self.assertTrue(any(x["season"] == "2017-18" and "not the games'" in x["why"] for x in r["review"]))

    def test_part_of_a_season_is_held(self):
        r = self.seasons("Ralph Jordan", [self.st("Georgia", "Georgia Bulldogs men's basketball", 1947, 1950)],
                         [("1947-48", "Georgia", 18, 10), ("1948-49", "Georgia", 17, 13), ("1949-50", "Georgia", 4, 2)])
        self.assertEqual(sorted(r["seasons"]), ["61|1947-48", "61|1948-49"])


class SurnameOnly(unittest.TestCase):
    """B339: a season list that prints the coach's surname alone. Holy Cross's and Eastern Michigan's own lines."""
    def rows(self, lines, coach_list):
        ln = [dict(season=s, coach=c, coach_title=None, w=w, l=l, how="yearly_record", source_url="list") for s, c, w, l in lines]
        cl = [dict(coach=c, coach_title=c, w=w, l=l, source_url="coaches", **{"from": a, "to": z}) for c, a, z, w, l in coach_list]
        r = built(programs={"107": dict(team="Holy Cross Crusaders", article="x", seasons=ln, coach_list=cl)}, names={"107": dict(name="Holy Cross", full="Holy Cross Crusaders")})
        return {k.split("|")[1]: [(x["name"], x["title"], x["w"], x["l"]) for x in v] for k, v in r["seasons"].items()}

    def test_the_coach_list_names_him(self):
        got = self.rows([("1998-99", "Raynor", 7, 20), ("2009-10", "Kearney", 9, 22)], [("Bill Raynor", 1994, 1999, 54, 83), ("Sean Kearney", 2009, 2010, 9, 22)])
        self.assertEqual(got, {"1998-99": [("Bill Raynor", "Bill Raynor", 7, 20)], "2009-10": [("Sean Kearney", "Sean Kearney", 9, 22)]})

    def test_only_the_one_man_of_that_season_and_surname(self):
        self.assertEqual(self.rows([("1965-66", "Ockerman", 15, 3)], [("Richard Adams", 1960, 1966, 32, 21)]), {})       # the two tables differ
        self.assertEqual(self.rows([("2009-10", "Kearney", 9, 22)], [("Sean Kearney", 2009, 2010, 9, 22), ("Pat Kearney", 2009, 2010, 0, 0)]), {})     # made up: two men
        self.assertEqual(self.rows([("1940-41", "Rynearson/Worzniak", 4, 13)], [("Frank Worzniak", 1940, 1941, 4, 13)]), {})

    def test_a_record_the_coach_list_disputes_stays_blank(self):
        self.assertEqual(self.rows([("1900-01", "Dick", 0, 4)], [("M. Everett Dick", 1900, 1901, 0, 2)]), {"1900-01": [("M. Everett Dick", "M. Everett Dick", None, None)]})


class Vacated(unittest.TestCase):
    """B341: Prairie View's real 2025-26, 19-18 on the floor and 15-17 on ESPN's stale line."""

    def tag(self, page):
        line = dict(cid="1", first="Byron", last="Smith", team="2504", w=15, l=17, born=None, birthplace=None, source="espn/1")
        games = {"2025-26": {"2504": [(f"{i:03d}", str(i), i < 19) for i in range(37)]}}
        P = {"2504": dict(team="Prairie View A&M Panthers", article="Prairie View A&M Panthers basketball", seasons=[], coach_list=[])}
        was, RG.W.cached_title = RG.W.cached_title, lambda t: {"wikitext": page} if page else None
        try:
            r = built(espn={("2025-26", "2504"): [line]}, games=games, programs=P, names={"2504": dict(name="Prairie View A&M", full="Prairie View A&M Panthers")})
        finally:
            RG.W.cached_title = was
        return bool(r["seasons"]["2504|2025-26"][0].get("vacated"))

    def test_only_when_a_page_says_so(self):
        self.assertFalse(self.tag("Prairie View finished 19-18."))                          # made-up page texts
        self.assertTrue(self.tag("The NCAA made the school vacate its wins."))
        self.assertTrue(self.tag(None))                                                      # no page to read: as before


if __name__ == "__main__":
    unittest.main()
