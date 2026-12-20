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


if __name__ == "__main__":
    unittest.main()
