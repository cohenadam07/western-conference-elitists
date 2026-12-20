"""B164: one man a program's list and its article spell two ways is one coach, and only then."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402


def coach(cid, name, wiki=None, teams=("2210",)):
    return dict(id=cid, name=name, wiki=wiki, born=None, espn=None, teams=list(teams))


def reg(rows, coaches):
    """rows: {"team|season": [(coach id, w, l), ...]}"""
    return dict(coaches={c["id"]: c for c in coaches},
                seasons={k: [dict(coach=c, w=w, l=l) for c, w, l in v] for k, v in rows.items()},
                names={"2210": {"name": "Elon"}, "2439": {"name": "UNLV"}, "282": {"name": "Indiana State"}})


def both(team, years, linked, plain, w=None, l=None):
    """The article's row (linked, with the record) and the list's row (plain) for each season."""
    return {f"{team}|{y}-{str(y + 1)[2:]}": [(linked, w, l), (plain, None, None)] for y in years}


DOAK = coach("bob-doak", "Bob Doak", "Bob Doak")


class Names(unittest.TestCase):
    def test_spellings_of_one_man(self):
        for a, b in [("Bob Doak", 'Robert "Bob" Doak'), ("Daniel Meenan", "Daniel Meehan"), ("Craig Rasmuson", "Craig Rasmusson"),
                     ("Jim Baechtold", "James E. Baechtold"), ("Graydon Eggers", "G. P. Eggers"), ("Bryan Morse", "Brian Morse"),
                     ("Dave Aaron", "David Aaron"), ("Fritz Crisler", "Herbert (Fritz) Crisler"), ("Erv Inniger", "Ervin Inniger")]:
            self.assertTrue(RG.same_man_name(a, b), (a, b))

    def test_two_men(self):
        for a, b in [("Charlie Spoonhour", "Jay Spoonhour"), ("John Smith", "James Smith"), ("Bob Smith", "Bill Smith"),
                     ("Bob Smith Jr.", "Bob Smith Sr."), ("Gordon B. Stauffer", "Gordon C. Stauffer"), ("Harry W. Crum", "Maud Crum"),
                     ("Doc Sauers", "Richard Sauers"), ("Bob Doak", "Bob Dolan")]:
            self.assertFalse(RG.same_man_name(a, b), (a, b))


class ListedTwice(unittest.TestCase):
    def test_the_lists_spelling_joins_the_linked_coach(self):
        # Elon, 1949-50 to 1952-53: the article links Bob Doak, the list gives 'Robert "Bob" Doak' plain
        r = reg(both("2210", range(1949, 1953), "bob-doak", "robert-bob-doak-2210", 10, 12),
                [DOAK, coach("robert-bob-doak-2210", 'Robert "Bob" Doak')])
        self.assertEqual(RG.moves(r, {})[0], {"robert-bob-doak-2210": "bob-doak"})

    def test_a_father_and_son_in_one_season_stay_two(self):
        # UNLV 2003-04: Charlie Spoonhour went 6-6, then his son Jay 12-7 (both linked, two articles)
        rows = {"2439|2003-04": [("charlie-spoonhour", 6, 6), ("jay-spoonhour", 12, 7)]}
        r = reg(rows, [coach("charlie-spoonhour", "Charlie Spoonhour", "Charlie Spoonhour", ("2439",)),
                       coach("jay-spoonhour", "Jay Spoonhour", "Jay Spoonhour", ("2439",))])
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "both linked, to different articles")

    def test_a_season_with_a_record_for_each_is_two_men(self):
        rows = {"2210|1950-51": [("bob-doak", 5, 4), ("robert-bob-doak-2210", 7, 6)]}
        r = reg(rows, [DOAK, coach("robert-bob-doak-2210", 'Robert "Bob" Doak')])
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "a season with a record for each")

    def test_a_season_only_the_plain_one_has_holds_the_pair(self):
        rows = {**both("2210", range(1949, 1951), "bob-doak", "robert-bob-doak-2210"), "2210|1955-56": [("robert-bob-doak-2210", None, None)]}
        r = reg(rows, [DOAK, coach("robert-bob-doak-2210", 'Robert "Bob" Doak')])
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "a season of his the other doesn't have")

    def test_two_plain_spellings_are_held(self):
        rows = {"2210|1925-26": [("g-elliot-hatfield-2210", None, None), ("g-elliott-hatfield-2210", None, None)]}
        r = reg(rows, [coach("g-elliot-hatfield-2210", "G. Elliot Hatfield"), coach("g-elliott-hatfield-2210", "G. Elliott Hatfield")])
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "neither linked")

    def test_two_titles_for_one_article_join(self):
        # Indiana State: "Gordon B. Stauffer (Michigan State)" redirects to Gordon C. Stauffer's article (born 1930-05-21);
        # B108 held them only because the list and the article each gave 1967-68 to 1973-74
        rows = {**both("282", range(1967, 1974), "gordon-c-stauffer", "gordon-b-stauffer"),
                **{f"282|{y}-{str(y + 1)[2:]}": [("gordon-c-stauffer", None, None)] for y in range(1974, 1981)}}
        r = reg(rows, [coach("gordon-c-stauffer", "Gordon C. Stauffer", "Gordon C. Stauffer", ("282",)),
                       coach("gordon-b-stauffer", "Gordon B. Stauffer (Michigan State)", "Gordon B. Stauffer (Michigan State)", ("282",))])
        bio = {"Gordon C. Stauffer": dict(born="1930-05-21", resolved_title="Gordon C. Stauffer"),
               "Gordon B. Stauffer (Michigan State)": dict(born="1930-05-21", resolved_title="Gordon C. Stauffer")}
        self.assertEqual(RG.moves(r, bio)[0], {"gordon-b-stauffer": "gordon-c-stauffer"})

    def test_a_title_for_someone_else_with_his_name_joins_the_coach(self):
        # Indiana State: "Birch Bayh" links the senator's article (no coaching biography); "Birch Bayh (basketball)" the coach
        rows = both("282", range(1919, 1923), "birch-bayh-basketball", "birch-bayh")
        r = reg(rows, [coach("birch-bayh-basketball", "Birch Bayh (Indiana State)", "Birch Bayh (basketball)", ("282",)),
                       coach("birch-bayh", "Birch Bayh", "Birch Bayh", ("282",))])
        bio = {"Birch Bayh (basketball)": dict(born="1893-09-29", resolved_title="Birch Bayh (coach)")}
        self.assertEqual(RG.moves(r, bio)[0], {"birch-bayh": "birch-bayh-basketball"})


class B178(unittest.TestCase):
    """B178: the registry's own pairs (Dec 20 2026)."""

    def test_a_title_with_no_article_reads_as_no_link(self):
        # Chattanooga's 1915-16: "John Spiegel" (a title with no article) and "Johnny Spiegel", whose article gives it
        r = reg({"236|1915-16": [("john-spiegel", None, None), ("johnny-spiegel", None, None)]},
                [coach("john-spiegel", "John Spiegel", "John Spiegel", ("236",)),
                 coach("johnny-spiegel", "Johnny Spiegel", "Johnny Spiegel", ("236",))])
        r["names"]["236"] = {"name": "Chattanooga"}
        bio = {"Johnny Spiegel": dict(stints=[dict(team="Chattanooga", role="head", **{"from": 1915, "to": 1916})])}
        self.assertEqual(RG.moves(r, bio)[0], {"john-spiegel": "johnny-spiegel"})
        # both titles read: two articles, held as before
        self.assertEqual(RG.moves(r, {**bio, "John Spiegel": dict(stints=[])})[0], {})

    def test_two_plain_spellings_with_every_season_alike_join(self):
        # Albany 1936-37 to 1942-43: "G. Elliot Hatfield" and "G. Elliott Hatfield", neither linked, the same seven
        rows = {f"399|{y}-{str(y + 1)[2:]}": [("g-elliot-hatfield-399", None, None), ("g-elliott-hatfield-399", None, None)]
                for y in range(1936, 1943)}
        r = reg(rows, [coach("g-elliot-hatfield-399", "G. Elliot Hatfield", None, ("399",)),
                       coach("g-elliott-hatfield-399", "G. Elliott Hatfield", None, ("399",))])
        r["names"]["399"] = {"name": "UAlbany"}
        self.assertEqual(len(RG.moves(r, {})[0]), 1)
        # one season apart: still held ("neither linked")
        del rows["399|1942-43"]
        rows["399|1942-43"] = [("g-elliot-hatfield-399", None, None)]
        r = reg(rows, [coach("g-elliot-hatfield-399", "G. Elliot Hatfield", None, ("399",)),
                       coach("g-elliott-hatfield-399", "G. Elliott Hatfield", None, ("399",))])
        r["names"]["399"] = {"name": "UAlbany"}
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertIn("neither linked", [h["why"] for h in held])

    def test_a_season_inside_his_run_there_joins(self):
        # High Point: "Tom Quinn" 1962-63, 1964-65, 1965-66 (22-7, 29-4, 19-7) and "Thomas Quinn" 1963-64 (25-7)
        rows = {"2272|1962-63": [("tom-quinn-151", 22, 7)], "2272|1963-64": [("thomas-quinn-2272", 25, 7)],
                "2272|1964-65": [("tom-quinn-151", 29, 4)], "2272|1965-66": [("tom-quinn-151", 19, 7)],
                "151|1966-67": [("tom-quinn-151", 7, 17)]}
        r = reg(rows, [coach("tom-quinn-151", "Tom Quinn", None, ("151", "2272")),
                       coach("thomas-quinn-2272", "Thomas Quinn", None, ("2272",))])
        r["names"].update({"2272": {"name": "High Point"}, "151": {"name": "East Carolina"}})
        self.assertEqual(RG.inside_moves(r), {"thomas-quinn-2272": "tom-quinn-151"})
        # a season outside his run there stays apart
        rows["2272|1961-62"] = rows.pop("2272|1963-64")
        r["seasons"] = {k: [dict(coach=c, w=w, l=l) for c, w, l in v] for k, v in rows.items()}
        self.assertEqual(RG.inside_moves(r), {})


if __name__ == "__main__":
    unittest.main()
