"""B128: rows of the coach registry that name no person, two men in one name, and one coach twice in a season.

The cases are the registry's own (cbcs-bundles registry.json, Dec 17 2026): "Lamar Cardinals" stood as Lamar's head
coach for 54 seasons (751-741, in the career rankings), "No coach" as one man at 42 programs (499-390),
"Chris Holtmann/Jake Diebler" as one man with Ohio State's 22-14 of 2023-24, and Indiana State's coach list gave
each man twice, once with his college ("Royce Waltman (Slippery Rock)")."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402

NAMES = {"2320": dict(name="Lamar", full="Lamar Cardinals"), "194": dict(name="Ohio State", full="Ohio State Buckeyes"),
         "282": dict(name="Indiana State", full="Indiana State Sycamores"), "103": dict(name="Boston College", full="Boston College Eagles"),
         "233": dict(name="South Dakota", full="South Dakota Coyotes"), "2169": dict(name="Delaware State", full="Delaware State Hornets")}


def coach(cid, name, teams):
    return dict(id=cid, name=name, wiki=None, wiki_url=None, born=None, birthplace=None, espn=None, teams=teams)


def row(cid, name, w=None, l=None, sources=("program",), games=None):
    return dict(name=name, title=None, w=w, l=l, interim=False, src=["u"], confirmed=True, sources=list(sources), coach=cid, games=games)


def reg(coaches, seasons):
    return dict(coaches={c["id"]: c for c in coaches}, seasons=seasons, names=NAMES)


class NotAPerson(unittest.TestCase):
    def test_placeholders(self):
        for n in ("No coach", "No Coach", "No team (WWII)", "No varsity team due to World War I", "---Program Suspended---",
                  "student coaches", "Team captains", "South Dakota (Division II)", "Army (Division I)", "None", "No scores recorded"):
            self.assertTrue(RG.not_a_person(n), n)

    def test_the_program_itself(self):
        self.assertTrue(RG.not_a_person("Lamar Cardinals", NAMES["2320"]))
        self.assertTrue(RG.not_a_person("South Dakota", NAMES["233"]))
        self.assertTrue(RG.not_a_person("South Dakota (Division I)", NAMES["233"]))
        self.assertFalse(RG.not_a_person("Lamar Cardinals", NAMES["194"]))      # only at his own program

    def test_people_are_people(self):
        for n in ("Nolan Richardson", "Noel Johnson", "Herbert (Fritz) Crisler", "Bill Hodges (Purdue / Marian, (Ind.)", "Lamar Hoover"):
            self.assertFalse(RG.not_a_person(n, NAMES["2320"]), n)


class ASchoolIsNotAPerson(unittest.TestCase):
    """B167: the registry's own cells (Dec 20 2026). "Niagara University Purple Eagles" stood as Niagara's coach for
    31 seasons, 1979-80 to 2011-12 (439-463); the real men's own college after their name stays a man."""
    NIAGARA = dict(name="Niagara", full="Niagara Purple Eagles")

    def test_the_program_under_a_longer_name(self):
        self.assertTrue(RG.not_a_person("Niagara University Purple Eagles", self.NIAGARA))
        self.assertTrue(RG.not_a_person("Niagara University Purple Eagles"))           # its "University" alone says so

    def test_school_names_and_link_leftovers(self):
        for n in ("South Park Junior College", "Normal School ]]", "Normal School and", "Teachers College", "College ]]", "University ]]"):
            self.assertTrue(RG.not_a_person(n), n)

    def test_his_college_after_his_name_is_still_him(self):
        for n in ("Duane Klueh (Indiana State)", "John Smith (Kansas State University)", "Bill Hodges (Purdue / Marian, (Ind.)",
                  "Tommy Joe Eagles", "Joe Mihalich", "Ed Diddle"):
            self.assertFalse(RG.not_a_person(n, self.NIAGARA), n)
        self.assertFalse(RG.not_a_person("Tommy Joe Eagles", dict(name="Auburn", full="Auburn Tigers")))

    def test_the_seasons_keep_their_record_with_no_coach(self):
        r = reg([coach("niagara-university-purple-eagles", "Niagara University Purple Eagles", ["315"]), coach("joe-mihalich", "Joe Mihalich", ["315"])],
                {"315|2003-04": [row("niagara-university-purple-eagles", "Niagara University Purple Eagles", 22, 10)],
                 "315|2004-05": [row("joe-mihalich", "Joe Mihalich", 20, 10, sources=("infobox",))]})
        r["names"] = dict(NAMES, **{"315": self.NIAGARA})
        RG.clean(r)
        self.assertNotIn("315|2003-04", r["seasons"])
        self.assertEqual([(u["w"], u["l"], u["why"]) for u in r["uncoached"]["315|2003-04"]], [(22, 10, "names no person")])
        self.assertIn("niagara-university-purple-eagles", r["removed"])
        self.assertEqual(r["seasons"]["315|2004-05"][0]["coach"], "joe-mihalich")

class TooYoung(unittest.TestCase):
    """B168: the registry's own rows (Dec 20 2026). ESPN gave Mike Morrell (UNC Asheville head coach from 2018-19) a
    birth on 2003-11-24, so his card said "first head job at 14.9"; Mississippi State's list links its 1970-71 cell
    "Kermit Davis Sr" to his son's article (born 1959)."""
    BIO = {"Mike Morrell (basketball)": dict(born=None), "Kermit Davis": dict(born="1959-12-14"), "Kermit Davis Sr.": dict(born=None),
           "Phelps Darby": dict(born="1881-10-17"), "Sonny Allen": dict(born="1936-03-08")}

    def reg(self):
        cs = [dict(coach("mike-morrell-basketball", "Mike Morrell", ["2427"]), wiki="Mike Morrell (basketball)", born="2003-11-24", birthplace="Elizabethton, TN, USA"),
              dict(coach("kermit-davis", "Kermit Davis", ["344", "145"]), wiki="Kermit Davis", born="1959-12-14"),
              dict(coach("kermit-davis-sr", "Kermit Davis Sr.", ["344"]), wiki="Kermit Davis Sr."),
              dict(coach("phelps-darby", "Phelps Darby", ["84"]), wiki="Phelps Darby", born="1881-10-17"),
              dict(coach("sonny-allen", "Sonny Allen", ["2674", "2309"]), wiki="Sonny Allen", born="1936-03-08")]
        return reg(cs, {"2427|2018-19": [row("mike-morrell-basketball", "Mike Morrell", 4, 27, sources=("espn", "infobox"))],
                        "344|1970-71": [row("kermit-davis", "Kermit Davis Sr")],
                        "344|1971-72": [row("kermit-davis-sr", "Kermit Davis Sr.", 12, 14)],
                        "145|2018-19": [row("kermit-davis", "Kermit Davis", 20, 13)],
                        "84|1901-02": [row("phelps-darby", "Phelps Darby", 4, 4)],
                        "2674|1949-50": [row("sonny-allen", "Sonny Allen", 15, 8)],
                        "2309|1975-76": [row("sonny-allen", "Sonny Allen", 15, 11)]})

    def test_espns_birthdate_that_makes_him_a_boy_is_not_used(self):
        r = RG.too_young(self.reg(), self.BIO)
        self.assertIsNone(r["coaches"]["mike-morrell-basketball"]["born"])
        self.assertEqual(r["coaches"]["mike-morrell-basketball"]["birthplace"], "Elizabethton, TN, USA")
        self.assertEqual(r["seasons"]["2427|2018-19"][0]["coach"], "mike-morrell-basketball")       # his seasons stay his

    def test_his_articles_birthdate_is_kept(self):
        r = RG.too_young(self.reg(), self.BIO)
        self.assertEqual(r["coaches"]["kermit-davis"]["born"], "1959-12-14")
        self.assertEqual(r["coaches"]["phelps-darby"]["born"], "1881-10-17")

    def test_a_season_before_the_articles_man_was_17_goes_to_the_other_man(self):
        r = RG.too_young(self.reg(), self.BIO)
        self.assertEqual(r["seasons"]["344|1970-71"][0]["coach"], "kermit-davis-sr")              # the one other Kermit Davis there
        self.assertEqual(r["seasons"]["145|2018-19"][0]["coach"], "kermit-davis")                 # the son's own seasons stay
        self.assertEqual(r["seasons"]["2674|1949-50"][0]["coach"], "sonny-allen-2674")            # no other: the name's own id
        self.assertEqual(r["coaches"]["sonny-allen-2674"]["teams"], ["2674"])
        self.assertIsNone(r["coaches"]["sonny-allen-2674"]["wiki"])
        self.assertEqual(r.get("moved", {}), {})          # Kermit Davis and Sonny Allen keep other seasons: no forward

    def test_an_id_that_loses_every_season_forwards(self):
        r = reg([dict(coach("walter-davis-basketball", "Walter Davis", ["12"]), wiki="Walter Davis (basketball)", born="1954-09-09")],
                {"12|1924-25": [row("walter-davis-basketball", "Walter Davis", 7, 4)]})
        RG.too_young(r, {"Walter Davis (basketball)": dict(born="1954-09-09")})
        self.assertEqual(r["seasons"]["12|1924-25"][0]["coach"], "walter-davis-12")
        self.assertEqual(r["moved"], {"walter-davis-basketball": "walter-davis-12"})

    def test_a_student_coach_of_20_stays(self):
        r = RG.too_young(self.reg(), self.BIO)                                                     # Indiana 1901-02, born 1881
        self.assertEqual(r["seasons"]["84|1901-02"][0]["coach"], "phelps-darby")
        self.assertEqual(len(r["young"]), 3)

class ArticleBirthdate(unittest.TestCase):
    """B173: the registry's own entries (Dec 20 2026). ESPN's placeholder 1900-01-01 stood for Jim Shaw (Texas A&M-Corpus
    Christi, head coach from 2023-24), 123.8 at his first head job; his article gives 1980-09-25. Mike Morrell's
    article gives 1982-08-22 beside ESPN's 2003-11-24; Patrick Chambers's article gives 1970-12-13, which the registry
    never took, as for 121 coaches whose articles were read after their entries were made."""

    def test_the_articles_birthdate_wins(self):
        cs = [dict(coach("jim-shaw-basketball", "Jim Shaw", ["357"]), wiki="Jim Shaw (basketball)", born="1900-01-01"),
              dict(coach("mike-morrell-basketball", "Mike Morrell", ["2427"]), wiki="Mike Morrell (basketball)", born="2003-11-24"),
              dict(coach("patrick-chambers", "Patrick Chambers", ["104"]), wiki="Patrick Chambers"),
              dict(coach("dru-joyce-iii", "Dru Joyce III", ["2184"]), wiki="Dru Joyce III", born="2003-10-07")]
        r = reg(cs, {"357|2023-24": [row("jim-shaw-basketball", "Jim Shaw")],
                     "2427|2018-19": [row("mike-morrell-basketball", "Mike Morrell")],
                     "104|2009-10": [row("patrick-chambers", "Patrick Chambers")],
                     "2184|2024-25": [row("dru-joyce-iii", "Dru Joyce III")]})
        bio = {"Jim Shaw (basketball)": dict(born="1980-09-25"), "Mike Morrell (basketball)": dict(born="1982-08-22"),
               "Patrick Chambers": dict(born="1970-12-13"), "Dru Joyce III": dict(born=None)}
        RG.too_young(r, bio)
        self.assertEqual([r["coaches"][c]["born"] for c in ("jim-shaw-basketball", "mike-morrell-basketball", "patrick-chambers")],
                         ["1980-09-25", "1982-08-22", "1970-12-13"])
        self.assertIsNone(r["coaches"]["dru-joyce-iii"]["born"])          # his article gives none: B168's rule still drops ESPN's

    def test_an_article_about_a_man_who_never_coached_is_not_his(self):
        # B174: Kansas State 1933-34 to 1938-39 link "Frank Root", which leads to Frank K. Root (born 1856, no coaching)
        cs = [dict(coach("frank-root", "Frank Root", ["2306"]), wiki="Frank Root", born="1856-06-23", birthplace="Jersey City, New Jersey"),
              dict(coach("dan-d-antoni", "Dan D'Antoni", ["276"]), wiki="Dan D'Antoni", born="1947-07-09")]
        r = reg(cs, {"2306|1933-34": [row("frank-root", "Frank Root")], "276|2014-15": [row("dan-d-antoni", "Dan D'Antoni")]})
        RG.too_young(r, {"Frank Root": dict(born="1856-06-23", stints=[]),
                         "Dan D'Antoni": dict(born="1947-07-09", stints=[dict(team="Marshall", role="head")])})
        self.assertEqual([r["coaches"]["frank-root"][k] for k in ("wiki", "born", "birthplace")], [None, None, None])
        self.assertEqual(r["seasons"]["2306|1933-34"][0]["coach"], "frank-root")           # his seasons stay his
        self.assertEqual(r["coaches"]["dan-d-antoni"]["born"], "1947-07-09")                 # 67 at Marshall, and a coach

    def test_an_article_with_no_birthdate_leaves_his_alone(self):
        r = reg([dict(coach("a-coach", "A Coach", ["145"]), wiki="A Coach", born="1960-01-02")],     # a made-up man
                {"145|2018-19": [row("a-coach", "A Coach")]})
        RG.too_young(r, {"A Coach": dict(born=None)})
        self.assertEqual(r["coaches"]["a-coach"]["born"], "1960-01-02")

class Names(unittest.TestCase):
    def test_a_college_after_the_name_goes(self):
        self.assertEqual(RG.drop_school("Duane Klueh (Indiana State)"), "Duane Klueh")
        self.assertEqual(RG.drop_school("Bill Hodges (Purdue / Marian, (Ind.)"), "Bill Hodges")

    def test_a_nickname_stays(self):
        self.assertEqual(RG.drop_school("Herbert (Fritz) Crisler"), "Herbert (Fritz) Crisler")
        self.assertEqual(RG.drop_school("Franklin (Cappy) Cappon"), "Franklin (Cappy) Cappon")

    def test_two_men(self):
        self.assertEqual(RG.joined("Chris Holtmann/Jake Diebler"), ["Chris Holtmann", "Jake Diebler"])
        self.assertIsNone(RG.joined("Bill Hodges (Purdue / Marian, (Ind.)"))   # the slash is inside his colleges
        self.assertIsNone(RG.joined("Royce Waltman"))

    def test_two_men_with_and(self):
        """B166: the registry's own cells (cbcs-bundles registry.json): Campbell 1968-69, Arkansas State 2007-08."""
        self.assertEqual(RG.joined("Fred McCall & Danny Roberts"), ["Fred McCall", "Danny Roberts"])
        self.assertEqual(RG.joined("Shawn Forrest and Al Grushkin"), ["Shawn Forrest", "Al Grushkin"])
        self.assertEqual(RG.joined("Charles F. Miller AND Clyde McCoy"), ["Charles F. Miller", "Clyde McCoy"])
        for one in ("Sandy Anderson", "Andy Landers", "Brandon Andrews", "Herbert (Fritz) Crisler", "Ron \"Fang\" Mitchell"):
            self.assertIsNone(RG.joined(one), one)

    def test_the_name_a_title_gives(self):
        self.assertEqual(RG.linked_name(dict(wiki="Charles F. Miller (coach)")), "Charles F. Miller")
        self.assertEqual(RG.linked_name(dict(wiki="Shawn Forrest")), "Shawn Forrest")
        self.assertEqual(RG.linked_name(dict(wiki=None)), "")
        self.assertEqual(RG.linked_name(None), "")


class Clean(unittest.TestCase):
    def test_lamar_cardinals_leaves_the_coaches_and_the_season_keeps_its_record(self):
        r = reg([coach("lamar-cardinals-2320", "Lamar Cardinals", ["2320"])],
                {"2320|2009-10": [row("lamar-cardinals-2320", "Lamar Cardinals", 14, 18)]})
        RG.clean(r)
        self.assertNotIn("lamar-cardinals-2320", r["coaches"])
        self.assertNotIn("2320|2009-10", r["seasons"])
        self.assertEqual([(x["w"], x["l"], x["why"]) for x in r["uncoached"]["2320|2009-10"]], [(14, 18, "names no person")])
        self.assertEqual(r["removed"]["lamar-cardinals-2320"], dict(name="Lamar Cardinals", why="names no person"))

    def test_a_placeholder_beside_a_real_coach_leaves_him_alone(self):
        r = reg([coach("no-coach-103", "No coach", ["103"]), coach("bob", "Bob Real", ["103"])],
                {"103|1919-20": [row("no-coach-103", "No coach"), row("bob", "Bob Real", 5, 4)]})
        RG.clean(r)
        self.assertEqual([x["coach"] for x in r["seasons"]["103|1919-20"]], ["bob"])

    def test_holtmann_and_diebler_each_get_the_season_split_with_the_record_unknown(self):
        r = reg([coach("chris-holtmann", "Chris Holtmann", ["194"]), coach("jake-diebler", "Jake Diebler", ["194"]),
                 coach("chris-holtmann-jake-diebler-194", "Chris Holtmann/Jake Diebler", ["194"])],
                {"194|2022-23": [row("chris-holtmann", "Chris Holtmann", 16, 19)],
                 "194|2023-24": [row("chris-holtmann-jake-diebler-194", "Chris Holtmann/Jake Diebler", 22, 14, games=["2023-11-06", "2024-03-26", 36, 22, 14])],
                 "194|2024-25": [row("jake-diebler", "Jake Diebler", 17, 15)]})
        RG.clean(r)
        got = r["seasons"]["194|2023-24"]
        self.assertEqual([x["coach"] for x in got], ["chris-holtmann", "jake-diebler"])
        self.assertTrue(all(x["split_unknown"] and x["w"] is None and x["l"] is None and x["games"] is None for x in got))
        self.assertNotIn("chris-holtmann-jake-diebler-194", r["coaches"])
        self.assertEqual(r["removed"]["chris-holtmann-jake-diebler-194"]["why"], "two men in one name")

    def test_a_half_with_no_coach_at_that_program_is_left_out(self):
        r = reg([coach("dan-monson", "Dan Monson", ["135"]), coach("jim-molinari", "Jim Molinari", ["2710"])],
                {"135|2005-06": [row("dan-monson", "Dan Monson", 16, 13)], "135|2006-07": [row("dan-monson", "Dan Monson/Jim Molinari", 9, 22)],
                 "2710|2007-08": [row("jim-molinari", "Jim Molinari", 12, 19)]})
        RG.clean(r)
        self.assertEqual([(x["coach"], x["w"]) for x in r["seasons"]["135|2006-07"]], [("dan-monson", None)])
        self.assertEqual(r["cleaned"]["left_out"], 1)

    def test_neither_half_known_leaves_the_season_with_no_coach(self):
        r = reg([coach("x-y", "Clyde Carpenter/Ed Chinske", ["149"])], {"149|1942-43": [row("x-y", "Clyde Carpenter/Ed Chinske", 15, 9)]})
        RG.clean(r)
        self.assertEqual(r["uncoached"]["149|1942-43"][0]["why"], "two men in one name")
        self.assertNotIn("x-y", r["coaches"])

    def test_the_man_the_row_is_already_his_wins_a_tie(self):
        r = reg([coach("gj-1959", "Greg Jackson", ["2169"]), coach("gj-coach", "Greg Jackson", ["2169"]), coach("kw", "Keith Walker", ["2169"])],
                {"2169|2001-02": [row("gj-1959", "Greg Jackson")], "2169|2012-13": [row("gj-coach", "Greg Jackson", 15, 18)],
                 "2169|2013-14": [row("gj-coach", "Greg Jackson/Keith Walker", 9, 21)], "2169|2014-15": [row("kw", "Keith Walker", 18, 18)]})
        RG.clean(r)
        self.assertEqual([x["coach"] for x in r["seasons"]["2169|2013-14"]], ["gj-coach", "kw"])

    def test_one_coach_twice_in_a_season_is_one_row_and_his_name_loses_his_college(self):
        r = reg([coach("royce-waltman", "Royce Waltman (Slippery Rock)", ["282"])],
                {"282|1999-00": [row("royce-waltman", "Royce Waltman (Slippery Rock)"), row("royce-waltman", "Royce Waltman", 14, 15, sources=("program", "yearly"))]})
        RG.clean(r)
        self.assertEqual([(x["name"], x["w"]) for x in r["seasons"]["282|1999-00"]], [("Royce Waltman", 14)])
        self.assertEqual(r["coaches"]["royce-waltman"]["name"], "Royce Waltman")
        self.assertEqual(r["cleaned"]["duplicates"], 1)

    def test_a_real_coach_with_a_joined_display_name_takes_his_own_name(self):
        r = reg([coach("mike-boyd", "Rex Hughes/Mike Boyd", ["2309", "325"]), coach("rex-hughes", "Rex Hughes", ["2309"])],
                {"2309|1976-77": [row("rex-hughes", "Rex Hughes", 3, 24)], "2309|1977-78": [row("mike-boyd", "Rex Hughes/Mike Boyd", 6, 21)],
                 "325|1990-91": [row("mike-boyd", "Mike Boyd", 12, 16)]})
        RG.clean(r)
        self.assertEqual(r["coaches"]["mike-boyd"]["name"], "Mike Boyd")
        self.assertEqual([x["coach"] for x in r["seasons"]["2309|1977-78"]], ["rex-hughes"])
        self.assertNotIn("mike-boyd", r["removed"])

    def test_and_names_two_men_each_known_at_the_program(self):
        """B166: Campbell's list gave 1968-69 to "Fred McCall & Danny Roberts" (McCall resigned in January 1969 and
        Roberts finished the season): one man, 20-10. Each has his own seasons there, so each gets 1968-69 split."""
        r = reg([coach("fred-mccall-basketball-coach", "Fred McCall", ["2097"]), coach("danny-roberts-2097", "Danny Roberts", ["2097"]),
                 coach("fred-mccall-danny-roberts-2097", "Fred McCall & Danny Roberts", ["2097"])],
                {"2097|1967-68": [row("fred-mccall-basketball-coach", "Fred McCall", 16, 10)],
                 "2097|1968-69": [row("fred-mccall-danny-roberts-2097", "Fred McCall & Danny Roberts", 20, 10)],
                 "2097|1969-70": [row("danny-roberts-2097", "Danny Roberts", 24, 7)]})
        RG.clean(r)
        got = r["seasons"]["2097|1968-69"]
        self.assertEqual([(x["coach"], x["w"], x["split_unknown"]) for x in got], [("fred-mccall-basketball-coach", None, True), ("danny-roberts-2097", None, True)])
        self.assertEqual(r["removed"]["fred-mccall-danny-roberts-2097"]["why"], "two men in one name")

    def test_the_man_the_cell_links_to_keeps_his_half(self):
        """B166: "Shawn Forrest and Al Grushkin" links Shawn Forrest's article and is his only row at Arkansas State:
        he keeps the season, under his own name, and isn't removed. Al Grushkin has no coach there, so he's left out."""
        c = coach("shawn-forrest", "Shawn Forrest and Al Grushkin", ["2032"])
        c["wiki"] = "Shawn Forrest"
        r = reg([coach("dickey-nutt", "Dickey Nutt", ["2032"]), c],
                {"2032|2007-08": [row("dickey-nutt", "Dickey Nutt", 10, 20), row("shawn-forrest", "Shawn Forrest and Al Grushkin")]})
        RG.clean(r)
        self.assertEqual([(x["coach"], x["name"]) for x in r["seasons"]["2032|2007-08"]], [("dickey-nutt", "Dickey Nutt"), ("shawn-forrest", "Shawn Forrest")])
        self.assertEqual(r["coaches"]["shawn-forrest"]["name"], "Shawn Forrest")
        self.assertNotIn("shawn-forrest", r["removed"])
        self.assertEqual(r["cleaned"]["left_out"], 1)

    def test_a_link_to_neither_man_counts_for_nothing(self):
        c = coach("x", "Clyde Carpenter/Ed Chinske", ["149"])
        c["wiki"] = "Somebody Else (coach)"
        r = reg([c], {"149|1942-43": [row("x", "Clyde Carpenter/Ed Chinske", 15, 9)]})
        RG.clean(r)
        self.assertEqual(r["uncoached"]["149|1942-43"][0]["why"], "two men in one name")
        self.assertNotIn("x", r["coaches"])

    def test_two_cells_for_one_season_that_name_no_one_are_one_season(self):
        """B166: George Washington's two pages give 1917-18 as "Goesbeck & Murphy" and "Bertram Groesbeck and Murphy";
        the season had two rows with no coach before this. With no coach known, one row; with his link, him."""
        r = reg([coach("gm", "Goesbeck & Murphy", ["45"]), coach("no", "No coach listed", ["2026"]), coach("nc", "No Coach", ["2026"])],
                {"45|1917-18": [row("gm", "Goesbeck & Murphy")], "2026|1919-20": [row("nc", "No Coach"), row("no", "No coach listed")]})
        RG.clean(r)
        self.assertEqual(len(r["uncoached"]["2026|1919-20"]), 1)
        self.assertEqual(r["uncoached"]["2026|1919-20"][0]["src"], ["u"])
        b = coach("bertram-groesbeck", "Bertram Groesbeck and Murphy", ["45"])
        b["wiki"] = "Bertram Groesbeck"
        r = reg([coach("gm", "Goesbeck & Murphy", ["45"]), b],
                {"45|1917-18": [row("gm", "Goesbeck & Murphy"), row("bertram-groesbeck", "Bertram Groesbeck and Murphy")]})
        RG.clean(r)
        self.assertEqual([x["coach"] for x in r["seasons"]["45|1917-18"]], ["bertram-groesbeck"])
        self.assertNotIn("45|1917-18", r["uncoached"])

    def test_a_season_with_no_coach_keeps_the_row_with_its_record(self):
        r = reg([coach("a", "No coach", ["103"]), coach("b", "No team", ["103"])],
                {"103|1918-19": [row("a", "No coach"), row("b", "No team", 3, 4)]})
        RG.clean(r)
        self.assertEqual([(x["w"], x["l"]) for x in r["uncoached"]["103|1918-19"]], [(3, 4)])

    def test_an_assistant_with_no_head_seasons_is_not_removed(self):
        r = reg([coach("asst", "No Name Assistant", [])], {})
        RG.clean(r)
        self.assertIn("asst", r["coaches"])

    def test_a_clean_registry_is_unchanged(self):
        r = reg([coach("bob", "Bob Real", ["103"])], {"103|2001-02": [row("bob", "Bob Real", 20, 10)]})
        RG.clean(r)
        self.assertEqual(r["seasons"], {"103|2001-02": [row("bob", "Bob Real", 20, 10)]})
        self.assertEqual(r["cleaned"], dict(uncoached_rows=0, split=0, left_out=0, duplicates=0, removed=0, renamed=0, too_many_games=0))


class CommasInNames(unittest.TestCase):
    """B172: Drexel's list gives two seasons to two men in one cell joined by a comma, and Oakland's gives its 1978-79
    coach surname first (the registry, Dec 20 2026)."""

    def test_a_comma_between_two_full_names_is_two_men(self):
        self.assertEqual(RG.joined("Walter S. Brokaw, F. Bennett"), ["Walter S. Brokaw", "F. Bennett"])
        self.assertEqual(RG.joined("F. Bennett, G. Doughty"), ["F. Bennett", "G. Doughty"])

    def test_a_comma_before_a_suffix_or_a_given_name_is_one_man(self):
        for n in ("Joe Dean, Jr.", "John Thompson, Jr.", "Mitchell, Frederick"):
            self.assertIsNone(RG.joined(n), n)

    def test_surname_first_is_turned_around(self):
        self.assertEqual(RG.unreverse("Mitchell, Frederick"), "Frederick Mitchell")
        self.assertEqual(RG.unreverse("Joe Dean, Jr."), "Joe Dean, Jr.")
        self.assertEqual(RG.unreverse("Smith, Jr."), "Smith, Jr.")

    def test_drexel(self):
        NAMES["2182"] = dict(name="Drexel", full="Drexel Dragons")
        r = reg([coach("walter-s-brokaw-2182", "Walter S. Brokaw", ["2182"]),
                 coach("walter-s-brokaw-f-bennett-2182", "Walter S. Brokaw, F. Bennett", ["2182"]),
                 coach("f-bennett-g-doughty-2182", "F. Bennett, G. Doughty", ["2182"])],
                {"2182|1906-07": [row("walter-s-brokaw-2182", "Walter S. Brokaw", 10, 3)],
                 "2182|1907-08": [row("walter-s-brokaw-f-bennett-2182", "Walter S. Brokaw, F. Bennett")],
                 "2182|1908-09": [row("f-bennett-g-doughty-2182", "F. Bennett, G. Doughty")]})
        out = RG.clean(r)
        self.assertEqual([(x["coach"], x.get("split_unknown")) for x in out["seasons"]["2182|1907-08"]], [("walter-s-brokaw-2182", True)])
        self.assertFalse(out["seasons"].get("2182|1908-09"))
        self.assertEqual(out["uncoached"]["2182|1908-09"][0]["why"], "two men in one name")
        self.assertEqual(sorted(out["removed"]), ["f-bennett-g-doughty-2182", "walter-s-brokaw-f-bennett-2182"])

    def test_a_season_with_its_games_is_left_whole(self):
        # Charlotte 2017-18: splitting it would leave its 29 games with no coach, as Ohio State's 2023-24 (B162)
        NAMES["2429"] = dict(name="Charlotte", full="Charlotte 49ers")
        r = reg([coach("houston-fancher", "Houston Fancher", ["2429"]), coach("mark-price", "Mark Price", ["2429"])],
                {"2429|2016-17": [row("mark-price", "Mark Price")],
                 "2429|2017-18": [row("houston-fancher", "Mark Price, Houston Fancher", games=["g1"])]})
        out = RG.clean(r)
        self.assertEqual([x["coach"] for x in out["seasons"]["2429|2017-18"]], ["houston-fancher"])

    def test_oakland(self):
        r = reg([coach("mitchell-frederick-2473", "Mitchell, Frederick", ["2473"])],
                {"2473|1978-79": [row("mitchell-frederick-2473", "Mitchell, Frederick", 12, 15)]})
        out = RG.clean(r)
        self.assertEqual(out["coaches"]["mitchell-frederick-2473"]["name"], "Frederick Mitchell")
        self.assertEqual([(x["name"], x["w"], x["l"]) for x in out["seasons"]["2473|1978-79"]], [("Frederick Mitchell", 12, 15)])


class TooManyGames(unittest.TestCase):
    """B175: the registry's own rows (Dec 20 2026)."""

    def test_a_record_no_season_could_hold_is_unknown(self):
        NAMES.update({"2057": dict(name="Belmont", full="Belmont Bruins"), "2752": dict(name="Xavier", full="Xavier Musketeers"),
                      "2483": dict(name="Oregon", full="Oregon Ducks")})
        r = reg([coach("don-purdy", "Don Purdy", ["2057"]), coach("ned-wulk", "Ned Wulk", ["2752"]), coach("john-warren", "John Warren", ["2483"])],
                {"2057|1978-79": [row("don-purdy", "Don Purdy", 116, 138)],        # his 8 seasons' total on one line
                 "2752|1952-53": [row("ned-wulk", "Ned Wulk", 161, 12)],           # the list's own typo
                 "2483|1944-45": [row("john-warren", "John Warren", 30, 15)]})     # 45 games, a real wartime season
        out = RG.clean(r)
        self.assertEqual([(x["w"], x["l"], x.get("games_over")) for x in out["seasons"]["2057|1978-79"]], [(None, None, 254)])
        self.assertEqual([(x["w"], x["l"]) for x in out["seasons"]["2752|1952-53"]], [(None, None)])
        self.assertEqual([(x["w"], x["l"]) for x in out["seasons"]["2483|1944-45"]], [(30, 15)])
        self.assertEqual(out["cleaned"]["too_many_games"], 2)


class OtherTable(unittest.TestCase):
    """B176: Green Bay's own rows (cbcs-bundles registry.json and wiki/programs.json, Dec 20 2026). Its men's season
    list holds the women's table too: Carol Hammerle stood as a men's coach at 456-226."""
    GB = "https://en.wikipedia.org/wiki/List_of_Green_Bay_Phoenix_basketball_seasons"
    CL = "https://en.wikipedia.org/wiki/List_of_Green_Bay_Phoenix_men's_basketball_head_coaches"

    def yr(self, season, name, w, l):
        return dict(season=season, coach=name, coach_title=None, w=w, l=l, interim=False, source_url=self.GB, how="yearly_record")

    def progs(self):
        return {"2739": dict(team="Green Bay Phoenix", seasons=[
            self.yr("1973-74", "Carol Hammerle", 3, 9),
            self.yr("1981-82", "Dave Buss", 14, 13), self.yr("1981-82", "Carol Hammerle", 27, 8),
            self.yr("1982-83", "Dick Lien", 9, 19), self.yr("1982-83", "Carol Hammerle", 23, 9),
            self.yr("2025-26", "Doug Gottlieb", 18, 15), self.yr("2025-26", "Kayla Karius", 25, 9)],
            coach_list=[dict(coach="Dave Buss", coach_title="Dave Buss", **{"from": 1969, "to": 1982}, w=271, l=102, interim=False, source_url=self.CL),
                        dict(coach="Dick Lien", coach_title="Dick Lien", **{"from": 1982, "to": 1985}, w=22, l=62, interim=False, source_url=self.CL),
                        dict(coach="Doug Gottlieb", coach_title="Doug Gottlieb", **{"from": 2024, "to": 2027}, w=22, l=43, interim=False, source_url=self.CL)])}

    def reg(self):
        cs = [coach("dave-buss", "Dave Buss", ["2739"]), coach("dick-lien-2739", "Dick Lien", ["2739"]), coach("doug-gottlieb", "Doug Gottlieb", ["2739"]),
              coach("carol-hammerle-2739", "Carol Hammerle", ["2739"]), coach("kayla-karius", "Kayla Karius", ["2739"])]
        y = ("program", "yearly")
        return reg(cs, {"2739|1972-73": [row("dave-buss", "Dave Buss")],
                        "2739|1973-74": [row("carol-hammerle-2739", "Carol Hammerle", 3, 9, y)],
                        "2739|1981-82": [row("dave-buss", "Dave Buss", 14, 13, y), row("carol-hammerle-2739", "Carol Hammerle", 27, 8, y)],
                        "2739|1982-83": [row("dick-lien-2739", "Dick Lien", 9, 19, y), row("carol-hammerle-2739", "Carol Hammerle", 23, 9, y)],
                        "2739|2025-26": [dict(row("doug-gottlieb", "Doug Gottlieb", 18, 15, ("espn", "infobox") + y, ["2025-11-03", "2026-03-08", 33, 18, 15]), split=True),
                                         dict(row("kayla-karius", "Kayla Karius", 25, 9, y), split=True)]})

    def test_the_other_teams_coaches_go(self):
        r = self.reg()
        gone = RG.other_table(r, self.progs())
        self.assertEqual(sorted({g["coach"] for g in gone}), ["carol-hammerle-2739", "kayla-karius"])
        self.assertEqual([x["coach"] for x in r["seasons"]["2739|1981-82"]], ["dave-buss"])
        self.assertEqual(r["seasons"]["2739|2025-26"][0]["w"], 18)
        self.assertNotIn("split", r["seasons"]["2739|2025-26"][0])                    # no longer shared
        self.assertEqual(sorted(r["removed"]), ["carol-hammerle-2739", "kayla-karius"])

    def test_a_season_left_empty_is_the_coach_lists_man(self):
        r = self.reg()
        RG.other_table(r, self.progs())
        x = r["seasons"]["2739|1973-74"]
        self.assertEqual([(y["coach"], y["w"], y["l"], y["confirmed"]) for y in x], [("dave-buss", None, None, False)])

    def test_a_record_the_season_could_share_stays(self):
        # a made-up interim the coach list leaves out, 6-8 beside the man's 9-19: 42 games, one season's
        p = self.progs()
        p["2739"]["seasons"].append(self.yr("1982-83", "An Interim", 6, 8))
        r = self.reg()
        r["coaches"]["an-interim"] = coach("an-interim", "An Interim", ["2739"])
        r["seasons"]["2739|1982-83"].append(row("an-interim", "An Interim", 6, 8, ("program", "yearly")))
        RG.other_table(r, p)
        self.assertEqual([x["coach"] for x in r["seasons"]["2739|1982-83"]], ["dick-lien-2739", "an-interim"])


class TitleSuffix(unittest.TestCase):
    def test_the_articles_suffix_is_his_name(self):
        # B187: John Thompson III's card read "John Thompson" beside his father's "John Thompson, Jr."
        r = dict(coaches={"john-thompson-iii": dict(coach("john-thompson-iii", "John Thompson", ["46", "163"]), wiki="John Thompson III"),
                          "john-thompson-basketball": dict(coach("john-thompson-basketball", "John Thompson, Jr.", ["46"]), wiki="John Thompson (basketball)"),
                          "jeff-capel-iii": dict(coach("jeff-capel-iii", "Jeff Capel", ["201"]), wiki="Jeff Capel III"),
                          "frosty-cox": dict(coach("frosty-cox", "Forrest Cox", ["38"]), wiki="Frosty Cox")})
        self.assertEqual(RG.title_suffix(r), {"john-thompson-iii": ["John Thompson", "John Thompson III"], "jeff-capel-iii": ["Jeff Capel", "Jeff Capel III"]})
        self.assertEqual(r["coaches"]["john-thompson-basketball"]["name"], "John Thompson, Jr.")   # his own suffix stays
        self.assertEqual(r["coaches"]["frosty-cox"]["name"], "Forrest Cox")                        # another name is not a suffix


class OtherInitials(unittest.TestCase):
    def test_other_initials_are_another_man(self):
        # B186: Purdue (2509) 1902-03 "C.I. Freeman" (8-0) on O. L. Freeman, Middle Tennessee's (2393) 1945-46 coach;
        # Illinois (356) 1910-11 (6-6) and 1911-12 (8-8) "T.E. Thompson" on H. M. Thompson, Alcorn State (2016) 1944-45
        r = dict(names={}, coaches={"o-l-freeman": coach("o-l-freeman", "O. L. Freeman", ["2393", "2509"]),
                                    "h-m-thompson": coach("h-m-thompson", "H. M. Thompson", ["2016", "356"])},
                 seasons={"2509|1902-03": [row("o-l-freeman", "C.I. Freeman", 8, 0)], "2393|1945-46": [row("o-l-freeman", "O. L. Freeman")],
                          "356|1910-11": [row("h-m-thompson", "T.E. Thompson", 6, 6)], "356|1911-12": [row("h-m-thompson", "T.E. Thompson", 8, 8)],
                          "2016|1944-45": [row("h-m-thompson", "H. M. Thompson")]})
        got = RG.other_initials(r)
        self.assertEqual([(x["coach"], x["to"], x["seasons"]) for x in got], [("h-m-thompson", "t-e-thompson-356", 2), ("o-l-freeman", "c-i-freeman-2509", 1)])
        self.assertEqual(r["seasons"]["2509|1902-03"][0]["coach"], "c-i-freeman-2509")
        self.assertEqual(r["coaches"]["o-l-freeman"]["teams"], ["2393"])
        self.assertEqual(r["coaches"]["t-e-thompson-356"]["name"], "T.E. Thompson")

    def test_a_nickname_or_the_same_initial_stays(self):
        # D. V. "Tubby" Graves at Texas A&M (2626); Virginia Tech's (259) 1908-09 "R.M. Brown" on R. R. Brown
        r = dict(names={}, coaches={"d-v-graves": coach("d-v-graves", "D. V. Graves", ["2626"]), "r-r-brown": coach("r-r-brown", "R. R. Brown", ["259"])},
                 seasons={"2626|1920-21": [row("d-v-graves", "Tubby Graves")], "259|1908-09": [row("r-r-brown", "R.M. Brown", 4, 2)]})
        self.assertEqual(RG.other_initials(r), [])
        self.assertEqual(RG.initials("J. T. C. Wright"), "JTC")
        self.assertIsNone(RG.initials("Tubby Graves"))


class NonD1(unittest.TestCase):
    def test_a_non_d1_teams_seasons_go(self):
        # B185: Dave Bliss's Southwestern Christian ("3238", no name on the site), 2019-20 0-1 in 1 game, beside his New
        # Mexico 1988-89; Del Harris's 2025-26 at "185", 0-1, his only season. The game ids are made up.
        r = dict(names={"167": dict(name="New Mexico")},
                 coaches={"dave-bliss": coach("dave-bliss", "Dave Bliss", ["167", "3238"]), "del-harris-185": coach("del-harris-185", "Del Harris", ["185"])},
                 seasons={"167|1988-89": [row("dave-bliss", "Dave Bliss", sources=("program", "yearly"))],
                          "3238|2019-20": [row("dave-bliss", "Dave Bliss", 0, 1, sources=("espn",), games=["2019-11-05", "2019-11-05", 1, 0, 1])],
                          "185|2025-26": [row("del-harris-185", "Del Harris", 0, 1, sources=("espn",))]},
                 who={"2019-20": {"g1": {"3238": "dave-bliss", "167": "x"}}})
        self.assertEqual(RG.non_d1(r), ["185|2025-26", "3238|2019-20"])
        self.assertEqual(list(r["seasons"]), ["167|1988-89"])
        self.assertEqual(r["who"]["2019-20"]["g1"], {"167": "x"})
        self.assertEqual(r["coaches"]["dave-bliss"]["teams"], ["167"])
        self.assertNotIn("del-harris-185", r["coaches"])
        self.assertEqual(r["removed"]["del-harris-185"]["why"], "a non-D1 team's coach")


class LeftD1(unittest.TestCase):
    def test_a_schools_seasons_after_it_left_d1_go(self):
        # B190: Hartford (42), D1 to 2022-23: Tom Devitt's 2022-23 (5-23) stays, his 2024-25 0-0 from ESPN goes, and
        # Aaron Toomey, with only 2023-24 (7-18 in the program article), is removed; Centenary (2113), D1 to 2010-11:
        # Adam Walsh's 2013-14 (0-2 against D1 teams, ESPN) goes and so does he. Harvard (108) sat out 2020-21 and is
        # back in 2021-22, so Tommy Amaker's 2020-21 stays; Saint Francis (2598) is missing only from the newest list
        # (the season in progress), so Luke McConnell's 2025-26 stays. The lists are College Savant's own, cut down to
        # these four teams; the game id is made up.
        listed = {s: set(ts) for s, ts in {"2010-11": ["108", "2598", "42", "2113"], "2013-14": ["108", "2598", "42"], "2019-20": ["108", "2598", "42"],
                                            "2020-21": ["2598", "42"], "2021-22": ["108", "2598", "42"], "2022-23": ["108", "2598", "42"],
                                            "2023-24": ["108", "2598"], "2024-25": ["108", "2598"], "2025-26": ["108", "2598"], "2026-27": ["108"]}.items()}
        r = dict(names={t: dict(name=n) for t, n in [("42", "Hartford"), ("2113", "Centenary (LA)"), ("108", "Harvard"), ("2598", "Saint Francis")]},
                 coaches={c["id"]: c for c in [coach("tom-devitt", "Tom Devitt", ["42"]), coach("aaron-toomey-42", "Aaron Toomey", ["42"]),
                                                coach("adam-walsh-2113", "Adam Walsh", ["2113"]), coach("tommy-amaker", "Tommy Amaker", ["108"]),
                                                coach("luke-mcconnell-basketball", "Luke McConnell", ["2598"])]},
                 seasons={"42|2022-23": [row("tom-devitt", "Tom Devitt", 5, 23, sources=("espn", "infobox", "program", "yearly"))],
                          "42|2023-24": [row("aaron-toomey-42", "Aaron Toomey", 7, 18, sources=("program", "yearly"))],
                          "42|2024-25": [row("tom-devitt", "Tom Devitt", 0, 0, sources=("espn",))],
                          "2113|2013-14": [row("adam-walsh-2113", "Adam Walsh", 0, 2, sources=("espn",))],
                          "108|2020-21": [row("tommy-amaker", "Tommy Amaker")],
                          "2598|2025-26": [row("luke-mcconnell-basketball", "Luke McConnell", 7, 24, sources=("espn", "program", "yearly"))]},
                 who={"2013-14": {"g1": {"2113": "adam-walsh-2113", "2348": "x"}}})
        self.assertEqual(RG.left_d1(r, listed), ["2113|2013-14", "42|2023-24", "42|2024-25"])
        self.assertEqual(sorted(r["seasons"]), ["108|2020-21", "2598|2025-26", "42|2022-23"])
        self.assertEqual(r["who"]["2013-14"]["g1"], {"2348": "x"})
        self.assertEqual(r["coaches"]["tom-devitt"]["teams"], ["42"])
        self.assertEqual(sorted(r["removed"]), ["aaron-toomey-42", "adam-walsh-2113"])
        self.assertEqual(r["removed"]["adam-walsh-2113"]["why"], "coached only after his school left D1")
        self.assertEqual(r["left_d1"], {"2113|2013-14": "2010-11", "42|2023-24": "2022-23", "42|2024-25": "2022-23"})


class WhoFollows(unittest.TestCase):
    def test_a_game_goes_to_its_seasons_one_coach(self):
        # B183: Bethune-Cookman (2065) 2009-10, Clifford Reed's alone by B177, kept its games under Oregon State's
        # 1910-11 Clifford Reed; Ohio State (194) 2023-24 has two coaches and the cut unknown; Lamar (2320) 2019-20 none.
        # The game ids are made up.
        reg = dict(seasons={"2065|2009-10": [dict(coach="clifford-reed")], "194|2023-24": [dict(coach="chris-holtmann"), dict(coach="jake-diebler")]},
                   who={"2009-10": {"g1": {"2065": "clifford-reed-basketball-coach"}, "g2": {"2065": "clifford-reed"}},
                        "2023-24": {"g3": {"194": "chris-holtmann-jake-diebler-194"}}, "2019-20": {"g4": {"2320": "lamar-cardinals-2320"}}})
        got = RG.who_follows(reg)
        self.assertEqual(got, {"2065|2009-10": ["clifford-reed-basketball-coach", "clifford-reed", 1]})
        self.assertEqual(reg["who"]["2009-10"], {"g1": {"2065": "clifford-reed"}, "g2": {"2065": "clifford-reed"}})
        self.assertEqual(reg["who"]["2023-24"]["g3"]["194"], "chris-holtmann-jake-diebler-194")
        self.assertEqual(reg["who"]["2019-20"]["g4"]["2320"], "lamar-cardinals-2320")


class Build(unittest.TestCase):
    def setUp(self):
        import importlib.util           # by path: rosters puts pipeline/college, with College Savant's own build.py, first
        spec = importlib.util.spec_from_file_location("cbcs_build", os.path.join(os.path.dirname(os.path.abspath(__file__)), "build.py"))
        B = sys.modules.get("cbcs_build")
        if B is None:
            B = importlib.util.module_from_spec(spec); sys.modules["cbcs_build"] = B; spec.loader.exec_module(B)
        self.B = B
        B.REMOVED.clear(); B.REMOVED.update({"lamar-cardinals-2320"})

    def tearDown(self):
        self.B.REMOVED.clear()

    def test_a_stored_bundle_drops_the_removed_coach(self):
        b = dict(season="2009-10", league={}, cts={("2320", "lamar-cardinals-2320"): {"g": 30, "values": {}}, ("2320", "x"): {"g": 1, "values": {}}},
                 tfiles={"2320": {"lamar-cardinals-2320": {}, "x": {}}},
                 data=dict(games=dict(cols=["season", "team", "coach", "pts"], rows=[["2009-10", "2320", "lamar-cardinals-2320", 70], ["2009-10", "1", "y", 60]])))
        self.B.drop_removed(b)
        self.assertEqual(list(b["cts"]), [("2320", "x")])
        self.assertEqual(list(b["tfiles"]["2320"]), ["x"])
        self.assertEqual([r[2] for r in b["data"]["games"]["rows"]], [None, "y"])
        self.assertEqual(b["data"]["games"]["rows"][0][3], 70)               # the game stays

    def test_the_season_is_ranked_again_without_him(self):
        # B162: 2019-20 was ranked with "Lamar Cardinals" in it, so each real coach's stored percentile was a point or
        # more off the published values. Win% by hand, midrank: with him (55) the three rank 12, 38, 88; without, 17, 50, 83.
        unit = lambda w, pct: {"g": 30, "values": {"winpct": [w, 30]}, "pct": {"winpct": pct}, "ranked": True}
        b = dict(season="2019-20", league={"pools": {"winpct": 4}, "median": {"winpct": 52.5}, "other": 1},
                 cts={("2320", "lamar-cardinals-2320"): unit(55.0, 62), ("1", "a"): unit(40.0, 12), ("2", "b"): unit(50.0, 38), ("3", "c"): unit(60.0, 88)},
                 tfiles={}, data={})
        self.B.drop_removed(b)
        self.assertEqual({k[1]: c["pct"]["winpct"] for k, c in b["cts"].items()}, {"a": 17, "b": 50, "c": 83})
        self.assertEqual(b["league"]["pools"]["winpct"], 3)
        self.assertEqual(b["league"]["median"]["winpct"], 50.0)
        self.assertEqual(b["league"]["other"], 1)                          # the rest of the league block stays

    def test_a_season_that_loses_nobody_keeps_its_ranks(self):
        unit = lambda w, pct: {"g": 30, "values": {"winpct": [w, 30]}, "pct": {"winpct": pct}, "ranked": True}
        b = dict(season="2018-19", league={"pools": {"winpct": 99}}, cts={("1", "a"): unit(40.0, 1), ("2", "b"): unit(50.0, 2)}, tfiles={}, data={})
        self.B.drop_removed(b)
        self.assertEqual([c["pct"]["winpct"] for c in b["cts"].values()], [1, 2])   # not ranked again: stored as built
        self.assertEqual(b["league"]["pools"]["winpct"], 99)

    def test_stored_bundles_rank_as_built(self):
        """Every stored bundle in CBCS_OUT (a copy of cbcs-bundles, the cloud's) that loses nobody ranks again to
        exactly its stored percentiles: the ranking drop_removed reruns is pass one's own. Not the Mac's
        out/cbcs/bundles, which are Dec 3's and rank sec_poss the old way (B126)."""
        import copy
        out = os.environ.get("CBCS_OUT")
        d = os.path.join(out or "", "bundles")
        if not out or not os.path.isdir(d):
            self.skipTest("set CBCS_OUT to a copy of cbcs-bundles")
        self.B.REMOVED.clear()
        n = 0
        for f in sorted(os.listdir(d)):
            s = f.split(".")[0]
            if s == self.B.CURRENT:
                continue
            b = self.B.load_bundle(s) if os.path.dirname(self.B.bundle_path(s)) == d else None
            if b is None:
                self.skipTest("CBCS_OUT is not this machine's")
            want = {k: dict(c.get("pct") or {}) for k, c in b["cts"].items()}
            pools = dict(b["league"].get("pools") or {})
            c2 = copy.deepcopy(b)
            self.B.rank_season(c2)
            self.assertEqual({k: c["pct"] for k, c in c2["cts"].items()}, want, s)
            self.assertEqual(c2["league"]["pools"], pools, s)
            n += 1
        self.assertGreater(n, 0)

    def test_a_season_moved_by_the_season_follows_its_rows(self):
        # B183: Bethune-Cookman (2065) 2009-10, 33 games, stored under Oregon State's 1910-11 Clifford Reed's id; the
        # registry now gives the season to Clifford Reed (B177). Niagara (315) 2009-10 stood under the school's id (B167)
        # and the coach list gives it to Joe Mihalich (B179). The game ids and points below are made up.
        B = self.B
        B.ONE_COACH.clear(); B.ONE_COACH.update({("2009-10", "2065"): "clifford-reed", ("2009-10", "315"): "joe-mihalich"})
        B.REMOVED.update({"niagara-university-purple-eagles"})
        b = dict(season="2009-10", league={}, cts={("2065", "clifford-reed-basketball-coach"): {"g": 33, "coach": "clifford-reed-basketball-coach", "values": {}},
                                                    ("315", "niagara-university-purple-eagles"): {"g": 33, "coach": "niagara-university-purple-eagles", "values": {}}},
                 tfiles={"2065": {"clifford-reed-basketball-coach": {"a": 1}}},
                 data=dict(games=dict(cols=["season", "gid", "team", "coach", "pts"], rows=[["2009-10", "g1", "2065", "clifford-reed-basketball-coach", 70],
                                                                                         ["2009-10", "g1", "315", "niagara-university-purple-eagles", 60]])))
        try:
            got = B.follow_rows(b)
            B.drop_removed(b)
        finally:
            B.ONE_COACH.clear()
        self.assertEqual(got, [("2065", "clifford-reed-basketball-coach", "clifford-reed"), ("315", "niagara-university-purple-eagles", "joe-mihalich")])
        self.assertEqual(sorted(b["cts"]), [("2065", "clifford-reed"), ("315", "joe-mihalich")])        # Niagara's is not dropped now
        self.assertEqual(b["cts"][("2065", "clifford-reed")]["coach"], "clifford-reed")
        self.assertEqual(b["tfiles"]["2065"], {"clifford-reed": {"a": 1}})
        self.assertEqual([r[3] for r in b["data"]["games"]["rows"]], ["clifford-reed", "joe-mihalich"])

    def test_a_non_d1_teams_stored_season_goes(self):
        # B185: Dave Bliss's 2025-26 at Southwestern Christian ("3238"), 3 games, unranked; New Mexico's (167) entry stays
        B = self.B
        B.D1_TEAMS.clear(); B.D1_TEAMS.update({"167"})
        unit = {"g": 3, "values": {}, "ranked": False}
        b = dict(season="2025-26", league={"pools": {"winpct": 7}}, cts={("3238", "dave-bliss"): dict(unit), ("167", "x"): dict(unit, g=30, ranked=True, pct={"winpct": 50})},
                 tfiles={"3238": {"dave-bliss": {}}, "167": {"x": {}}},
                 data=dict(games=dict(cols=["season", "gid", "team", "coach"], rows=[["2025-26", "g1", "3238", "dave-bliss"], ["2025-26", "g1", "167", "x"]])))
        try:
            got = B.drop_non_d1(b)
        finally:
            B.D1_TEAMS.clear()
        self.assertEqual(got, [("3238", "dave-bliss")])
        self.assertEqual(list(b["cts"]), [("167", "x")])
        self.assertEqual(list(b["tfiles"]), ["167"])
        self.assertEqual([r[3] for r in b["data"]["games"]["rows"]], [None, "x"])
        self.assertEqual(b["cts"][("167", "x")]["pct"], {"winpct": 50})          # nobody ranked went: not ranked again
        self.assertEqual(b["league"]["pools"]["winpct"], 7)

    def test_a_stored_season_after_the_school_left_d1_goes(self):
        # B190: Centenary (2113) in 2025-26, Adam Walsh 0-1 against D1 teams, stored; Louisiana Tech's (2348) entry stays
        B = self.B
        B.D1_TEAMS.clear(); B.D1_TEAMS.update({"2113", "2348"}); B.LEFT_D1.clear(); B.LEFT_D1["2025-26"] = {"2113"}
        unit = {"g": 1, "values": {}, "ranked": False}
        b = dict(season="2025-26", league={"pools": {}}, cts={("2113", "adam-walsh-2113"): dict(unit), ("2348", "x"): dict(unit, g=30)},
                 tfiles={"2113": {"adam-walsh-2113": {}}, "2348": {"x": {}}},
                 data=dict(games=dict(cols=["season", "gid", "team", "coach"], rows=[["2025-26", "g1", "2113", "adam-walsh-2113"], ["2025-26", "g1", "2348", "x"]])))
        try:
            got = B.drop_non_d1(b)
            other = dict(b, season="2024-25", cts={("2113", "y"): dict(unit)}, tfiles={}, data={})
            kept = B.drop_non_d1(other)
        finally:
            B.D1_TEAMS.clear(); B.LEFT_D1.clear()
        self.assertEqual(got, [("2113", "adam-walsh-2113")])
        self.assertEqual(list(b["cts"]), [("2348", "x")])
        self.assertEqual(list(b["tfiles"]), ["2348"])
        self.assertEqual([r[3] for r in b["data"]["games"]["rows"]], [None, "x"])
        self.assertEqual(kept, [])                                  # only the seasons the registry names go

    def test_a_season_with_two_coaches_is_left(self):
        # Ohio State (194) 2023-24: Chris Holtmann and Jake Diebler, the cut unknown; one stored entry under the id of
        # both (B128) cannot be split from a bundle, so it is dropped as before
        B = self.B
        B.ONE_COACH.clear()
        B.REMOVED.update({"chris-holtmann-jake-diebler-194"})
        b = dict(season="2023-24", league={}, cts={("194", "chris-holtmann-jake-diebler-194"): {"g": 36, "values": {}}}, tfiles={}, data={})
        self.assertEqual(B.follow_rows(b), [])
        B.drop_removed(b)
        self.assertEqual(b["cts"], {})

    def test_the_gate_stops_a_fake_coach_and_a_doubled_season(self):
        rows = [dict(id="lamar-cardinals-2320", name="Lamar Cardinals", teams=["2320"])]
        with self.assertRaises(SystemExit):
            self.B.people_hold(rows, dict(rows=[]), NAMES)
        with self.assertRaises(SystemExit):
            self.B.people_hold([dict(id="h", name="Chris Holtmann/Jake Diebler", teams=["194"])], dict(rows=[]), NAMES)
        with self.assertRaises(SystemExit):
            self.B.people_hold([], dict(rows=[["1999-00", "282", "royce-waltman"], ["1999-00", "282", "royce-waltman"]]), NAMES)
        self.B.people_hold([dict(id="bob", name="Bob Real", teams=["103"])], dict(rows=[["1999-00", "282", None], ["1999-00", "282", None]]), NAMES)

    def test_a_season_with_no_coach_keeps_its_programs_row(self):
        I = dict(ap={}, E={}, spend={}, nets={}, ncaa={}, reg=dict(uncoached={"2320|2009-10": [dict(name="Lamar Cardinals", w=14, l=18, games=None, src=["u"], why="names no person")]}))
        t = self.B.programs_table(I, {}, {})
        self.assertEqual([r[:5] for r in t["rows"]], [["2009-10", "2320", None, 14, 18]])


class TwoSchools(unittest.TestCase):
    """B182, with the registry's own rows (Dec 20 2026)."""
    N = {"2230": dict(name="Fordham"), "2619": dict(name="Stony Brook"), "302": dict(name="UC Davis"), "2426": dict(name="Navy"),
         "36": dict(name="Colorado State"), "2464": dict(name="Northern Arizona")}

    def reg(self, coaches, seasons):
        return dict(coaches={c["id"]: c for c in coaches}, seasons=seasons, names=self.N)

    def linked(self, cid, name, title, teams):
        return dict(coach(cid, name, teams), wiki=title)

    def head(self, team, a, b):
        return dict(team=team, role="head", **{"from": a, "to": b})

    def test_a_coach_list_tenure_past_the_season_he_left(self):
        # Fordham's coach list: Nick Macarchuk 1987 to 2003, Bob Hill 1999 to 2003; his article: Fordham 1987 to 1999,
        # Stony Brook 1999 to 2005; Stony Brook's 2002-03 is 13-15. Fordham's 2002-03 games (26, 2-24) stood on his row.
        r = self.reg([self.linked("nick-macarchuk", "Nick Macarchuk", "Nick Macarchuk", ["2230", "2619"]), coach("bob-hill-2230", "Bob Hill", ["2230"])],
                     {"2230|2002-03": [row("nick-macarchuk", "Nick Macarchuk", games=["2002-11-22", "2003-03-10", 26, 2, 24]), row("bob-hill-2230", "Bob Hill")],
                      "2619|2002-03": [row("nick-macarchuk", "Nick Macarchuk", 13, 15, sources=("program", "yearly"))]})
        bio = {"Nick Macarchuk": dict(stints=[self.head("Fordham", 1987, 1999), self.head("Stony Brook", 1999, 2005)])}
        got = RG.two_schools(r, bio, {})
        self.assertEqual([x["season"] for x in got["dropped"]], ["2230|2002-03"])
        self.assertEqual([(x["coach"], x["games"]) for x in r["seasons"]["2230|2002-03"]], [("bob-hill-2230", ["2002-11-22", "2003-03-10", 26, 2, 24])])
        self.assertEqual(len(r["seasons"]["2619|2002-03"]), 1)

    def test_a_coach_list_row_alone_in_its_season_stays(self):
        r = self.reg([self.linked("nick-macarchuk", "Nick Macarchuk", "Nick Macarchuk", ["2230", "2619"])],
                     {"2230|2002-03": [row("nick-macarchuk", "Nick Macarchuk")],
                      "2619|2002-03": [row("nick-macarchuk", "Nick Macarchuk", 13, 15, sources=("program", "yearly"))]})
        bio = {"Nick Macarchuk": dict(stints=[self.head("Fordham", 1987, 1999), self.head("Stony Brook", 1999, 2005)])}
        self.assertEqual(RG.two_schools(r, bio, {})["dropped"], [])

    def test_a_namesakes_run_moves_to_its_own_card(self):
        # UC Davis's "Bob Hamilton" 1976-77 (14-12) and 1977-78 (19-10), no link, stood on Navy's Bob Hamilton (born 1941),
        # whose article gives Wittenberg 1970 to 1976 and Navy 1976 to 1980
        r = self.reg([self.linked("bob-hamilton-basketball-born-1941", "Bob Hamilton", "Bob Hamilton (basketball, born 1941)", ["2426", "302"])],
                     {"302|1976-77": [row("bob-hamilton-basketball-born-1941", "Bob Hamilton", 14, 12, sources=("program", "yearly"))],
                      "302|1977-78": [row("bob-hamilton-basketball-born-1941", "Bob Hamilton", 19, 10, sources=("program", "yearly"))],
                      "2426|1976-77": [row("bob-hamilton-basketball-born-1941", "Bob Hamilton")],
                      "2426|1977-78": [row("bob-hamilton-basketball-born-1941", "Bob Hamilton")]})
        bio = {"Bob Hamilton (basketball, born 1941)": dict(stints=[self.head("Wittenberg", 1970, 1976), self.head("Navy", 1976, 1980)])}
        got = RG.two_schools(r, bio, {"302": dict(seasons=[dict(season="1976-77", coach="Bob Hamilton", link=None)], coach_list=[])})
        self.assertEqual([(x["team"], x["to"], x["seasons"]) for x in got["namesake"]], [("302", "bob-hamilton-302", 2)])
        self.assertEqual({r["seasons"][k][0]["coach"] for k in ("302|1976-77", "302|1977-78")}, {"bob-hamilton-302"})
        self.assertEqual(r["coaches"]["bob-hamilton-basketball-born-1941"]["teams"], ["2426"])
        # a program row that links his article keeps the run his
        r2 = self.reg([self.linked("bob-hamilton-basketball-born-1941", "Bob Hamilton", "Bob Hamilton (basketball, born 1941)", ["2426", "302"])],
                      {k: [dict(x) for x in v] for k, v in r["seasons"].items()})
        for v in r2["seasons"].values():
            v[0]["coach"] = "bob-hamilton-basketball-born-1941"
        got = RG.two_schools(r2, bio, {"302": dict(seasons=[dict(season="1976-77", coach="Bob Hamilton", link="Bob Hamilton (basketball, born 1941)")], coach_list=[])})
        self.assertEqual(got["namesake"], [])

    def test_one_season_where_his_stints_meet_is_not_enough(self):
        # Rudy Lavik's article: Colorado Agricultural 1925 to 1927, Northern Arizona 1927 to 1932; Colorado State's coach
        # list gives him 1925 to 1928, so 1927-28 stands at both
        r = self.reg([self.linked("rudy-lavik", "Rudy Lavik", "Rudy Lavik", ["36", "2464"])],
                     {"36|1926-27": [row("rudy-lavik", "Rudy Lavik")], "36|1927-28": [row("rudy-lavik", "Rudy Lavik")],
                      "2464|1927-28": [row("rudy-lavik", "Rudy Lavik", sources=())]})
        bio = {"Rudy Lavik": dict(stints=[self.head("Colorado Agricultural", 1925, 1927), self.head("Northern Arizona / Arizona State–Flagstaff", 1927, 1932)])}
        self.assertEqual(RG.two_schools(r, bio, {}), dict(dropped=[], namesake=[]))


class CoachListFill(unittest.TestCase):
    """B179: the registry's own rows and coach lists (Dec 20 2026)."""
    TENNESSEE = [(7, 12), (0, 12), (11, 5), (13, 4), (11, 10), (8, 7)]       # 1926-27 to 1931-32, W. H. Britton's rows
    CELLS = [(9, 11), (10, 7), (11, 5)]                                        # 1932-33 to 1934-35, "Tennessee Volunteers"
    LIST = "https://en.wikipedia.org/wiki/List_of_Tennessee_Volunteers_head_basketball_coaches"

    def reg(self, rows, cells, line):
        seasons = {f"2633|{1926 + i}-{str(1927 + i)[2:]}": [dict(name="W. H. Britton", w=w, l=l, coach="w-h-britton", sources=["program", "yearly"])]
                   for i, (w, l) in enumerate(rows)}
        unc = {f"2633|{1926 + len(rows) + i}-{str(1927 + len(rows) + i)[2:]}": [dict(name="Tennessee Volunteers", w=w, l=l, games=None,
                                                                                       src=["https://en.wikipedia.org/wiki/Tennessee_Volunteers_basketball"], confirmed=True, why="names no person")]
               for i, (w, l) in enumerate(cells)}
        reg = dict(coaches={"w-h-britton": dict(id="w-h-britton", name="W. H. Britton", teams=["2633"])}, seasons=seasons, uncoached=unc,
                   names={"2633": {"name": "Tennessee"}}, cleaned=dict(uncoached_rows=len(unc)))
        return reg, {"2633": dict(coach_list=[dict(coach="W.H. Britton", coach_title="W.H. Britton", w=line[0], l=line[1], interim=False,
                                                   source_url=self.LIST, **{"from": 1926, "to": 1935})])}

    def test_the_list_and_the_seasons_agree(self):
        reg, progs = self.reg(self.TENNESSEE, self.CELLS, (80, 73))
        done = RG.coach_list_fill(reg, progs)
        self.assertEqual([k for k, _ in done], ["2633|1932-33", "2633|1933-34", "2633|1934-35"])
        r = reg["seasons"]["2633|1934-35"][0]
        self.assertEqual((r["coach"], r["w"], r["l"], r["named_by"], r["cell"]), ("w-h-britton", 11, 5, "coach_list", "Tennessee Volunteers"))
        self.assertEqual((reg["uncoached"], reg["cleaned"]["uncoached_rows"]), ({}, 0))

    def test_records_that_do_not_add_up_stay(self):
        # Lamar's Tic Price: the list says 112-113 for 2014 to 2021, the seasons add up to 111-109
        reg, progs = self.reg(self.TENNESSEE, self.CELLS, (80, 74))   # one loss off
        self.assertEqual(RG.coach_list_fill(reg, progs), [])
        self.assertEqual(len(reg["uncoached"]), 3)

    def test_a_season_off_the_record_stays(self):
        reg, progs = self.reg(self.TENNESSEE, self.CELLS[:2], (80, 73))
        self.assertEqual(RG.coach_list_fill(reg, progs), [])

    def test_a_season_with_no_record_stays(self):
        # a war year's cell, Florida's 1943-44 "No team (WWII)", has no record: no season of his
        reg, progs = self.reg(self.TENNESSEE, self.CELLS[:2] + [(None, None)], (69, 68))
        self.assertEqual(RG.coach_list_fill(reg, progs), [])
        reg, progs = self.reg(self.TENNESSEE, self.CELLS[:2] + [(0, 0)], (69, 68))   # a made-up 0-0 cell: no games, no season
        self.assertEqual(RG.coach_list_fill(reg, progs), [])

    def test_a_season_the_list_gives_two_men_stays(self):
        reg, progs = self.reg(self.TENNESSEE, self.CELLS, (80, 73))
        progs["2633"]["coach_list"].append(dict(coach="A Made-up Man", coach_title=None, w=None, l=None, interim=True,
                                                source_url=self.LIST, **{"from": 1934, "to": 1935}))
        self.assertEqual(RG.coach_list_fill(reg, progs), [])


class DoubledRows(unittest.TestCase):
    """B181: Ole Miss's rows and coach list (the registry, Dec 20 2026)."""
    JARVIS = [(10, 14), (10, 15), (11, 15), (13, 12), (14, 12), (15, 10), (8, 18), (6, 21), (11, 16), (10, 17)]   # 1968-69 to 1977-78
    WELTLICH = [(11, 16), (10, 17), (11, 16), (17, 13), (16, 14), (18, 12)]                                     # 1976-77 to 1981-82
    LIST = "https://en.wikipedia.org/wiki/List_of_Ole_Miss_Rebels_men's_basketball_head_coaches"

    def reg(self, jarvis_line=(87, 117)):
        seasons = {}
        for first, cid, name, recs in ((1968, "cob-jarvis", "Cob Jarvis", self.JARVIS), (1976, "bob-weltlich", "Bob Weltlich", self.WELTLICH)):
            for i, (w, l) in enumerate(recs):
                seasons.setdefault(f"145|{first + i}-{str(first + i + 1)[2:]}", []).append(dict(name=name, w=w, l=l, coach=cid, sources=["program", "yearly"]))
        reg = dict(coaches={c: dict(id=c, name=n, teams=["145"]) for c, n in (("cob-jarvis", "Cob Jarvis"), ("bob-weltlich", "Bob Weltlich"))},
                   seasons=seasons, names={"145": {"name": "Ole Miss"}})
        cl = [dict(coach="Cob Jarvis", coach_title="Cob Jarvis", w=jarvis_line[0], l=jarvis_line[1], interim=False, source_url=self.LIST, **{"from": 1968, "to": 1976}),
              dict(coach="Bob Weltlich", coach_title="Bob Weltlich", w=83, l=88, interim=False, source_url=self.LIST, **{"from": 1976, "to": 1982})]
        return reg, {"145": dict(coach_list=cl)}

    def test_the_season_goes_to_the_man_the_list_gives_it(self):
        reg, progs = self.reg()
        gone = RG.doubled_rows(reg, progs)
        self.assertEqual([(g["season"], g["coach"], g["kept"]) for g in gone],
                         [("145|1976-77", "cob-jarvis", "bob-weltlich"), ("145|1977-78", "cob-jarvis", "bob-weltlich")])
        self.assertEqual([r["coach"] for r in reg["seasons"]["145|1977-78"]], ["bob-weltlich"])
        self.assertEqual(len([1 for rs in reg["seasons"].values() for r in rs if r["coach"] == "cob-jarvis"]), 8)

    def test_a_tenure_that_does_not_add_up_keeps_both(self):
        reg, progs = self.reg(jarvis_line=(87, 118))     # one loss off his eight seasons
        self.assertEqual(RG.doubled_rows(reg, progs), [])
        self.assertEqual(len(reg["seasons"]["145|1976-77"]), 2)

    def test_two_records_that_differ_are_two_men(self):
        reg, progs = self.reg()
        reg["seasons"]["145|1976-77"][0]["w"] = 5        # a made-up record for Jarvis: a mid-season change, not a doubled row
        self.assertEqual([g["season"] for g in RG.doubled_rows(reg, progs)], ["145|1977-78"])



class RepeatedLines(unittest.TestCase):
    """B191, the rows already built: the registry's and the season lists' own rows (cbcs-bundles, Dec 2026)."""

    def setUp(self):
        line = lambda s, n, w, l, text: dict(season=s, coach=n, w=w, l=l, record_text=text, how="yearly_record")
        row = lambda cid, n, w, l: dict(coach=cid, name=n, w=w, l=l, sources=["program", "yearly"])
        self.progs = {"2619": dict(seasons=[line("1967-68", "Herb Brown", 7, 15, "7–15"), line("1968-69", "Herb Brown", 32, 18, "16–9"),
                                            line("1969-70", "Herb Brown", 16, 9, "16–9"), line("1969-70", "Rollie Massimino", 18, 6, "18–6"),
                                            line("1984-85", "Joe Castigle", 32, 22, "16–11")],
                                   coach_list=[dict(coach="Herb Brown", **{"from": 1964, "to": 1969}),
                                               dict(coach="Rollie Massimino", **{"from": 1969, "to": 1971})]),
                      "2565": dict(seasons=[line("1977-78", "Jim Dudley", 11, 14, "11–14"), line("1978-79", "Jim Dudley", 26, 28, "13–14")],
                                   coach_list=[])}
        self.reg = dict(coaches={"herb-brown": dict(name="Herb Brown"), "rollie-massimino": dict(name="Rollie Massimino"),
                                 "joe-castigle-2619": dict(name="Joe Castigle"), "jim-dudley-2565": dict(name="Jim Dudley")},
                        seasons={"2619|1967-68": [row("herb-brown", "Herb Brown", 7, 15)],
                                 "2619|1968-69": [row("herb-brown", "Herb Brown", 32, 18)],
                                 "2619|1969-70": [row("herb-brown", "Herb Brown", 16, 9), row("rollie-massimino", "Rollie Massimino", 18, 6)],
                                 "2619|1984-85": [row("joe-castigle-2619", "Joe Castigle", 32, 22)],
                                 "2565|1977-78": [row("jim-dudley-2565", "Jim Dudley", 11, 14)],
                                 "2565|1978-79": [row("jim-dudley-2565", "Jim Dudley", 26, 28)]},
                        who={})

    def wl(self, k):
        return [(x["coach"], x["w"], x["l"]) for x in self.reg["seasons"][k]]

    def test_a_line_counted_twice_reads_once(self):
        RG.repeated_lines(self.reg, self.progs)
        self.assertEqual(self.wl("2619|1968-69"), [("herb-brown", 16, 9)])
        self.assertEqual(self.wl("2619|1984-85"), [("joe-castigle-2619", 16, 11)])
        self.assertEqual(self.wl("2565|1978-79"), [("jim-dudley-2565", 13, 14)])
        self.assertEqual(self.wl("2565|1977-78"), [("jim-dudley-2565", 11, 14)])

    def test_a_line_given_again_past_his_years_goes(self):
        RG.repeated_lines(self.reg, self.progs)
        self.assertEqual(self.wl("2619|1969-70"), [("rollie-massimino", 18, 6)])
        self.assertIn("herb-brown", self.reg["coaches"])          # his other seasons stay

    def test_the_same_record_inside_his_years_stays(self):
        # a made-up list: Herb Brown's years run to 1970, so a 1969-70 line with 1968-69's record is his own
        self.progs["2619"]["coach_list"][0]["to"] = 1970
        RG.repeated_lines(self.reg, self.progs)
        self.assertEqual(self.wl("2619|1969-70"), [("herb-brown", 16, 9), ("rollie-massimino", 18, 6)])

    def test_the_clean_cap_no_longer_blanks_them(self):
        RG.repeated_lines(self.reg, self.progs)
        self.assertTrue(all(x["w"] + x["l"] <= RG.MAX_SEASON_GAMES for rs in self.reg["seasons"].values() for x in rs))


class SurnameLines(unittest.TestCase):
    """B192, the rows already built: the registry's rows with no record and the season lists' lines (Dec 2026)."""

    def setUp(self):
        line = lambda s, n, w, l: dict(season=s, coach=n, w=w, l=l, record_text=f"{w}–{l}", how="yearly_record",
                                       source_url="https://en.wikipedia.org/wiki/List")
        self.progs = {"107": dict(seasons=[line("1946-47", "Julian", 27, 3), line("1947-48", "Julian", 26, 4)]),
                      "2711": dict(seasons=[line("1975-76", "Miller", 25, 3)])}
        row = lambda cid, n: dict(coach=cid, name=n, w=None, l=None, sources=[], src=[])
        self.reg = dict(seasons={"107|1946-47": [row("doggie-julian", "Doggie Julian")],
                                 "107|1947-48": [row("doggie-julian", "Doggie Julian")],
                                 "2711|1975-76": [row("eldon-miller", "Eldon Miller")]}, who={}, coaches={})

    def test_the_mans_surname_gives_his_season_its_record(self):
        self.assertEqual(RG.surname_lines(self.reg, self.progs), ["107|1946-47", "107|1947-48", "2711|1975-76"])
        self.assertEqual([(x["w"], x["l"]) for x in self.reg["seasons"]["107|1946-47"]], [(27, 3)])
        self.assertEqual([(x["w"], x["l"]) for x in self.reg["seasons"]["2711|1975-76"]], [(25, 3)])

    def test_another_surname_gives_nothing(self):
        self.progs["2711"]["seasons"][0]["coach"] = "Means"       # a made-up line: Sonny Means's surname in Miller's season
        RG.surname_lines(self.reg, self.progs)
        self.assertEqual([(x["w"], x["l"]) for x in self.reg["seasons"]["2711|1975-76"]], [(None, None)])

    def test_a_game_season_keeps_its_games(self):
        self.reg["who"] = {"1975-76": {}}                         # made up: as if 1975-76 had its games on file
        RG.surname_lines(self.reg, self.progs)
        self.assertEqual([(x["w"], x["l"]) for x in self.reg["seasons"]["2711|1975-76"]], [(None, None)])


class WikiYearly(unittest.TestCase):
    """B191: the season lists' own lines (Wikipedia, cached Dec 2026), cut to the seasons that matter."""
    SB = ("{{CBB Yearly Record Subhead||name=[[Herb Brown]]|startyear=1964|conference=Independent|endyear=1969}}\n"
          "{{CBB Yearly Record Entry|championship=|season=1967–68|name=Herb Brown|overall=7–15|conference=3–4|confstanding=|postseason=}}\n"
          "{{CBB Yearly Record Entry|championship=|season=1968–69|name=Herb Brown|overall=16–9|conference=7–2|confstanding=|postseason=}}\n"
          "{{CBB Yearly Record Entry|championship=|season=1968–69|name=Herb Brown|overall=16–9|conference=7–2|confstanding=|postseason=}}\n"
          "{{CBB Yearly Record Entry|championship=|season=1969–70|name=Herb Brown|overall=16–9|conference=7–2|confstanding=|postseason=}}\n"
          "{{CBB Yearly Record Subhead||name=[[Rollie Massimino]]|startyear=1969|conference=Knickerbocker|endyear=1971}}\n"
          "{{CBB Yearly Record Entry|championship=|season=1969–70|name=Rollie Massimino|overall=18–6|conference=8–0|confstanding=|postseason=}}\n"
          "{{CBB Yearly Record Entry|championship=|season=1970–71|name=Rollie Massimino|overall=15–10|conference=7–2|confstanding=|postseason=}}\n")

    def setUp(self):
        import wiki
        self.W = wiki

    def rows(self, wt, team=None):
        return [(r["season"], r["coach"], r["w"], r["l"]) for r in self.W.parse_yearly(wt, "u", team)]

    def test_a_row_given_again_counts_once(self):
        # Stony Brook: 1968-69 twice, then the same line as 1969-70 past Herb Brown's years (the next subhead's)
        self.assertEqual(self.rows(self.SB), [("1967-68", "Herb Brown", 7, 15), ("1968-69", "Herb Brown", 16, 9),
                                              ("1969-70", "Rollie Massimino", 18, 6), ("1970-71", "Rollie Massimino", 15, 10)])

    def test_a_mistyped_span_is_its_own_season_or_a_repeat(self):
        # Temple's "1946–-47" is 1946-47; SIU Edwardsville's "1978–80" repeats 1978-79's line and counts once
        temple = ("{{CBB Yearly Record Entry | championship = | season = 1945–46 | name = Josh Cody | overall = 12–8 | conference = | confstanding = | postseason = }}\n"
                  "{{CBB Yearly Record Entry | championship = | season = 1946–-47 | name = Josh Cody | overall = 8–12 | conference = | confstanding = | postseason = }}\n")
        self.assertEqual(self.rows(temple), [("1945-46", "Josh Cody", 12, 8), ("1946-47", "Josh Cody", 8, 12)])
        siue = ("{{CBB Yearly Record Entry| season =1978–79 | name = Jim Dudley | overall = 13–14 | conference =}}\n"
                "{{CBB Yearly Record Entry| season =1978–80 | name = Jim Dudley | overall = 13–14 | conference =}}\n")
        self.assertEqual(self.rows(siue), [("1978-79", "Jim Dudley", 13, 14)])

    def test_a_mans_year_in_the_name_cell_is_not_a_man(self):
        # Illinois State's and Kansas City's lists name the man's year ("First"), under the subhead that names him
        isu = ("{{CBB Yearly Record Subhead| |name=[[Will Robinson (basketball)|Will Robinson]] |startyear=1970 |endyear=1972 |}}\n"
               "{{CBB Yearly Record Entry| season = [[1970-71 Illinois State Redbirds men's basketball team#Schedule|1970–71]] | name = First | overall = 16–10 | conference = 3–5}}\n"
               "{{CBB Yearly Record Entry| season = [[1971-72 Illinois State Redbirds men's basketball team#Schedule|1971–72]] | name = Second | overall = 16–10 | conference = 6–2}}\n")
        self.assertEqual(self.rows(isu), [("1970-71", "Will Robinson", 16, 10), ("1971-72", "Will Robinson", 16, 10)])
        kc = ("{{CBB Yearly Record Subhead | name = Lee Hunt | startyear = 1987 | endyear = 1994 }}\n"
              "{{CBB Yearly Record Entry| season = [[1987–88 NCAA Division I men's basketball season|1987—88]] | name = [[1987–88 UMKC Kangaroos men's basketball team|First]] | overall = 9–18 | conference = –}}\n")
        self.assertEqual(self.rows(kc), [("1987-88", "Lee Hunt", 9, 18)])

    def test_the_seasons_total_line_is_no_mans(self):
        # Illinois State 2021-22: Dan Muller 11-15, Brian Jones (interim) 2-5, then the season's 13-20 under Jones's subhead
        isu = ("{{CBB Yearly Record Subhead| |name=[[Dan Muller (basketball)|Dan Muller]] |startyear=2012 |endyear=2022 |}}\n"
               "{{CBB Yearly Record Entry| season = ''2021–22'' | name = Tenth | overall = 11–15 | conference = 4–9}}\n"
               "{{CBB Yearly Record Subhead| |name=[[Brian Jones (basketball, born 1971)|Brian Jones]] |startyear=2022 |endyear=2022 |}}\n"
               "{{CBB Yearly Record Entry| season = ''2022'' | name = Interim | overall = 2–5 | conference = 1–4}}\n"
               "{{CBB Yearly Record Entry| season = [[2021–22 Illinois State Redbirds men's basketball team#Schedule and results|2021–22]] | name = | overall = 13–20 | conference = 5–13}}\n")
        self.assertEqual(self.rows(isu), [("2021-22", "Dan Muller", 11, 15), ("2021-22", "Brian Jones", 2, 5)])

    def test_a_surname_alone_is_the_subheads_man(self):
        # UT Arlington's list gives surnames under full-name subheads, "Odgen" for Chris Ogden among them
        uta = ("{{CBB Yearly Record Subhead |name=[[Scott Cross (basketball coach)|Scott Cross]] |startyear=2013 |endyear=2018 |}}\n"
               "{{CBB Yearly Record Entry| season = 2017–2018 | name = Cross | overall = 21–13 | conference = 10–8}}\n"
               "{{CBB Yearly Record Subhead |name=[[Chris Ogden]] |startyear= 2018 |endyear= 2021 |}}\n"
               "{{CBB Yearly Record Entry| season = 2018–2019 | name = Ogden | overall =17-16 | conference =12-6}}\n"
               "{{CBB Yearly Record Entry| season = 2019–2020 | name = Odgen | overall = 14-18 | conference = 10-10}}\n"
               "{{CBB Yearly Record Subhead |name=[[Royce Johnson (basketball)|Royce Johnson]] |startyear=2023 |endyear=2023 |}}\n"
               "{{CBB Yearly Record Entry| season = 2023 | name = Johnson | overall = 2-5 | conference = 2-4}}\n")
        self.assertEqual(self.rows(uta), [("2017-18", "Scott Cross", 21, 13), ("2018-19", "Chris Ogden", 17, 16),
                                          ("2019-20", "Chris Ogden", 14, 18), ("2022-23", "Royce Johnson", 2, 5)])
        self.assertFalse(self.W._surname_of("Means", "Eldon Miller"))
        self.assertFalse(self.W._surname_of("Miller", "Miller"))

    def test_the_schools_name_in_the_cell_is_the_subheads_man(self):
        # Western Kentucky's list heads each man "Coach E. A. Diddle" and writes the school in the name cell
        wku = ("{{CBB yearly record subhead|\n | name = Coach J.L. Arthur\n | startyear = 1914\n | conference = Independent\n | endyear = 1916\n}}\n"
               "{{CBB yearly record entry\n | season = {{nowrap|1914–15}}\n | name = [[1914–15 Western Kentucky Hilltoppers basketball team|<small>Western Kentucky State<br />Normal School</small>]]\n | overall = 5–1\n | conference = \n}}\n"
               "{{CBB Yearly Record Entry\n | season = 1915–16\n | name = WKS\n | overall = 2–1\n | conference = \n}}\n"
               "{{CBB Yearly Record Subhead|\n | name = Coach L.T. Smith\n | startyear = 1921\n | conference = Independent\n | endyear = 1922\n}}\n"
               "{{CBB Yearly Record Entry\n | season = 1921–22\n | name = <small>Western Kentucky State<br />Normal School and<br />Teachers College</small>\n | overall = 3–1\n | conference = \n}}\n"
               "{{CBB Yearly Record Subhead\n | name = Coach [[E. A. Diddle]]\n | startyear = 1922\n | conference = Independent \n | endyear = 1926\n}}\n"
               "{{CBB Yearly Record Entry\n | season = 1922–23\n | name = [[1922–23 Western Kentucky Hilltoppers basketball team|WKS]]\n | overall = 12–2\n | conference = \n}}\n"
               "{{CBB Yearly Record Entry\n | season = 1923–24\n | name = WKS\n | overall = 9–9\n | conference = \n}}\n")
        self.assertEqual(self.rows(wku, team="Western Kentucky Hilltoppers"),
                         [("1914-15", "J.L. Arthur", 5, 1), ("1915-16", "J.L. Arthur", 2, 1), ("1921-22", "L.T. Smith", 3, 1),
                          ("1922-23", "E. A. Diddle", 12, 2), ("1923-24", "E. A. Diddle", 9, 9)])

    def test_a_coachless_season_table_and_the_coach_list(self):
        # Minnesota's season table has no coach column; its coach list gives Carl Nordly 1942 to 1944, 17-23, and
        # Weston Mitchell 1944 to 1945, 8-13 (the lists' own lines, cut to these three seasons)
        table = ("{| class=\"wikitable\"\n! Season !! Overall record !! Conference record !! Post-season !! Notes\n|-\n"
                 "| 1942–43|| 10–9|| 5–7|| none|| \n|-\n| 1943–44|| 7–14|| 2–10|| none|| \n|-\n| 1944–45|| 8–13|| 4–8|| none|| \n|}")
        bare = self.W.bare_seasons(table, "u")
        self.assertEqual({k: v[:2] for k, v in bare.items()}, {"1942-43": (10, 9), "1943-44": (7, 14), "1944-45": (8, 13)})
        cl = [dict(coach="Carl Nordly", w=17, l=23), dict(coach="Weston Mitchell", w=8, l=13)]
        exp = {s: [dict(season=s, coach=c, w=None, l=None)] for s, c in
               (("1942-43", "Carl Nordly"), ("1943-44", "Carl Nordly"), ("1944-45", "Weston Mitchell"))}
        filled = [dict(exp[s][0], w=bare[s][0], l=bare[s][1], coach_from="coach_list") for s in sorted(exp)]
        got = self.W.table_records_check(filled, cl, exp)
        self.assertEqual([(r["coach"], r["w"], r["l"]) for r in got],
                         [("Carl Nordly", 10, 9), ("Carl Nordly", 7, 14), ("Weston Mitchell", 8, 13)])
        cl[0] = dict(coach="Carl Nordly", w=18, l=22)          # a made-up coach-list W-L that the seasons don't add up to
        got = self.W.table_records_check(filled, cl, exp)
        self.assertEqual([(r["coach"], r["w"], r["l"]) for r in got],
                         [("Carl Nordly", None, None), ("Carl Nordly", None, None), ("Weston Mitchell", 8, 13)])

    def test_the_same_record_a_season_later_inside_his_years_is_his(self):
        # a made-up list: one man, the same overall and conference record two seasons running, both inside his years
        made_up = ("{{CBB Yearly Record Subhead|name=A Coach|startyear=1995|endyear=2003}}\n"
                   "{{CBB Yearly Record Entry|season=2001–02|name=A Coach|overall=7–21|conference=3–13}}\n"
                   "{{CBB Yearly Record Entry|season=2002–03|name=A Coach|overall=7–21|conference=3–13}}\n")
        self.assertEqual(self.rows(made_up), [("2001-02", "A Coach", 7, 21), ("2002-03", "A Coach", 7, 21)])


class EndYearList(unittest.TestCase):
    """B338: Mississippi State's real coach list lines (from, to as wiki.py reads them) and the men's own stints."""
    LINES = [("Babe McCarthy", 1956, 1966, 1955, 1965), ("Joe Dan Gold", 1966, 1971, 1965, 1970), ("Kermit Davis Sr.", 1971, 1978, 1970, 1977),
             ("Ron Greene", 1978, 1979, 1977, 1978), ("Jim Hatfield", 1979, 1982, 1978, 1981), ("Rick Ray", 2012, 2015, 2012, 2015)]

    def data(self, lines=None):
        lines = lines or self.LINES
        sl = lambda n: n.lower().replace(".", "").replace(" ", "-")
        P = {"344": dict(article="Mississippi State Bulldogs men's basketball", seasons=[], coach_list=[
            {"coach": n, "coach_title": n, "from": a, "to": b, "w": None, "l": None, "source_url": "List_of_x_head_coaches"} for n, a, b, _, _ in lines])}
        bio = {n: dict(name=n, resolved_title=n, source_url="own", stints=[{"team": "Mississippi State", "team_title": "Mississippi State Bulldogs men's basketball",
                                                                           "role": "head", "from": a, "to": b}]) for n, _, _, a, b in lines}
        seasons = {}
        for n, a, b, _, _ in lines:
            for y in range(a, b):
                seasons[f"344|{y}-{str(y + 1)[2:]}"] = [row(sl(n), n)]
        r = dict(coaches={sl(n): dict(coach(sl(n), n, ["344"]), wiki=n) for n, *_ in lines}, seasons=seasons, names={"344": dict(name="Mississippi State", full="Mississippi State Bulldogs")})
        return r, bio, P

    def test_the_seasons_move_back_a_year(self):
        r, bio, P = self.data()
        RG.end_year_lists(r, bio, P)
        who = lambda s: [x["coach"] for x in r["seasons"].get("344|" + s, [])]
        self.assertEqual([who(s) for s in ("1955-56", "1965-66", "1970-71", "1976-77", "1977-78", "1978-79", "1980-81")],
                         [["babe-mccarthy"], ["joe-dan-gold"], ["kermit-davis-sr"], ["kermit-davis-sr"], ["ron-greene"], ["jim-hatfield"], ["jim-hatfield"]])
        self.assertEqual((who("2012-13"), who("2014-15")), (["rick-ray"], ["rick-ray"]))        # by then the list counts by the first year

    def test_a_season_with_a_record_is_left(self):
        r, bio, P = self.data()
        r["seasons"]["344|1978-79"] = [row("ron-greene", "Ron Greene", 19, 8, ("program", "yearly"))]      # a made-up season-list row
        RG.end_year_lists(r, bio, P)
        self.assertEqual(r["seasons"]["344|1978-79"][0]["coach"], "ron-greene")

    def test_a_list_by_first_years_is_left(self):
        r, bio, P = self.data([(n, a, b, a, b) for n, a, b, _, _ in self.LINES])                 # made up: the articles start with the list
        was = {k: [x["coach"] for x in v] for k, v in r["seasons"].items()}
        self.assertEqual(RG.end_year_lists(r, bio, P), [])
        self.assertEqual({k: [x["coach"] for x in v] for k, v in r["seasons"].items()}, was)


class ArticleFill(unittest.TestCase):
    """B340: Lamar's real cells, coach list lines and articles: "Lamar Cardinals" stood where the man's name should."""

    def data(self, cell="Lamar Cardinals", w=16, l=13):
        P = {"2320": dict(article="Lamar Cardinals basketball", seasons=[], coach_list=[
            {"coach": "Jack Martin", "coach_title": "Jack Martin (basketball)", "from": 1951, "to": 1976, "w": 334, "l": 283, "source_url": "list"},
            {"coach": "Tic Price", "coach_title": "Tic Price", "from": 2014, "to": 2021, "w": 112, "l": 113, "source_url": "list"}])}
        st = lambda team, title, a, b, role="head": {"team": team, "team_title": title, "from": a, "to": b, "role": role}
        bio = {"Jack Martin (basketball)": dict(name="Jack Martin", resolved_title="Jack Martin (basketball)", born=None, birthplace=None, source_url="martin",
                                                stints=[st("Hardin\u2013Simmons", "Hardin\u2013Simmons Cowboys basketball", 1948, 1951), st("Lamar", "Lamar Cardinals men's basketball", 1951, 1976)]),
               "Tic Price": dict(name="Tic Price", resolved_title="Tic Price", born=None, birthplace=None, source_url="price",
                                 stints=[st("Lamar (assistant)", "Lamar Cardinals basketball", 2008, 2011, "assistant"), st("Lamar", None, 2014, 2021)])}
        r = reg([dict(coach("tic-price", "Tic Price", ["2320"]), wiki="Tic Price")],
                {"2320|2018-19": [row("tic-price", "Tic Price", 20, 13)], "2320|2019-20": [row("lamar", cell, 17, 15, games=["2019-11-05", "2020-03-11", 32, 17, 15])],
                 "2320|1951-52": [row("lamar", cell, w, l)]})                                             # its records made up
        r["coaches"]["lamar"] = coach("lamar", cell, ["2320"])
        r["who"] = {"2019-20": {"1": {"2320": "lamar"}}}
        return RG.clean(r), bio, P

    def test_the_men_whose_articles_and_list_give_the_seasons(self):
        r, bio, P = self.data()
        self.assertEqual(sorted(r["uncoached"]), ["2320|1951-52", "2320|2019-20"])
        self.assertEqual(RG.article_fill(r, bio, P), [("2320|1951-52", "jack-martin-basketball"), ("2320|2019-20", "tic-price")])
        x = r["seasons"]["2320|2019-20"][0]
        self.assertEqual((x["w"], x["l"], x["games"][2:], x["confirmed"], x["src"]), (17, 15, [32, 17, 15], True, ["u", "price"]))
        self.assertEqual(r["coaches"]["jack-martin-basketball"]["name"], "Jack Martin")
        self.assertEqual(r["uncoached"], {})
        RG.who_follows(r)
        self.assertEqual(r["who"]["2019-20"]["1"]["2320"], "tic-price")                 # his games, so his stored stats, follow

    def test_another_man_in_the_list_or_in_an_article(self):
        r, bio, P = self.data()
        P["2320"]["coach_list"][0]["coach"] = "Billy Tubbs"                              # made up: the list gives the season to another man
        bio["X Y"] = dict(name="X Y", resolved_title="X Y", source_url="xy", stints=[{"team": "Lamar", "team_title": "Lamar Cardinals basketball", "from": 2019, "to": 2020, "role": "head"}])   # made up
        self.assertEqual(RG.article_fill(r, bio, P), [])

    def test_a_division_ii_or_no_coach_cell_stays(self):
        for cell in ("Lamar Cardinals (Division II)", "No coach"):                        # made-up cells at Lamar
            r, bio, P = self.data(cell)
            self.assertEqual(RG.article_fill(r, bio, P), [], cell)


class FullBuildReadsBundlesBack(unittest.TestCase):
    """B562: a full build ranks a finished season the way the nightly build does, without the removed coaches."""

    def test_finished_seasons_come_back_through_load_bundle(self):
        import build as B
        from unittest import mock
        seen = {}
        raw = lambda s, I: {"season": s, "cts": {}, "from": "pass one"}
        with mock.patch.object(B, "inputs", lambda: {"R": {"seasons": {"2023-24": 1, B.CURRENT: 1}}}), \
                mock.patch.object(B, "season_list", lambda: ["2023-24", B.CURRENT]), \
                mock.patch.object(B, "pass_one", raw), mock.patch.object(B, "save_bundle", lambda b: None), \
                mock.patch.object(B, "load_bundle", lambda s: {"season": s, "cts": {}, "from": "load_bundle"}), \
                mock.patch.object(B, "pass_two", lambda b, I, p: seen.update(b)), \
                mock.patch.object(sys, "argv", ["build.py"]):
            B.main()
        self.assertEqual({s: b["from"] for s, b in seen.items()}, {"2023-24": "load_bundle", B.CURRENT: "pass one"})


if __name__ == "__main__":
    unittest.main()
