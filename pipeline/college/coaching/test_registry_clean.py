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

    def test_an_assistant_with_no_head_seasons_is_not_removed(self):
        r = reg([coach("asst", "No Name Assistant", [])], {})
        RG.clean(r)
        self.assertIn("asst", r["coaches"])

    def test_a_clean_registry_is_unchanged(self):
        r = reg([coach("bob", "Bob Real", ["103"])], {"103|2001-02": [row("bob", "Bob Real", 20, 10)]})
        RG.clean(r)
        self.assertEqual(r["seasons"], {"103|2001-02": [row("bob", "Bob Real", 20, 10)]})
        self.assertEqual(r["cleaned"], dict(uncoached_rows=0, split=0, left_out=0, duplicates=0, removed=0, renamed=0))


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
        b = dict(cts={("2320", "lamar-cardinals-2320"): {"g": 30}, ("2320", "x"): {"g": 1}},
                 tfiles={"2320": {"lamar-cardinals-2320": {}, "x": {}}},
                 data=dict(games=dict(cols=["season", "team", "coach", "pts"], rows=[["2009-10", "2320", "lamar-cardinals-2320", 70], ["2009-10", "1", "y", 60]])))
        self.B.drop_removed(b)
        self.assertEqual(list(b["cts"]), [("2320", "x")])
        self.assertEqual(list(b["tfiles"]["2320"]), ["x"])
        self.assertEqual([r[2] for r in b["data"]["games"]["rows"]], [None, "y"])
        self.assertEqual(b["data"]["games"]["rows"][0][3], 70)               # the game stays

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


if __name__ == "__main__":
    unittest.main()
