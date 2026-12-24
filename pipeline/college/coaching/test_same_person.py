"""B108: one man under two linked ids is merged when both titles resolve to one biography, and only then."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402


def reg(rows, coaches):
    return dict(coaches={c["id"]: c for c in coaches}, seasons={k: [dict(coach=c) for c in v] for k, v in rows.items()})


def coach(cid, wiki, born=None, teams=("1",)):
    return dict(id=cid, name=cid, wiki=wiki, born=born, espn=None, teams=list(teams))


BIO = {"Jay Wright": dict(resolved_title="Jay Wright", born="1961-12-24"),
       "Jay Wright (basketball)": dict(resolved_title="Jay Wright", born="1961-12-24"),
       "Mike Jones (basketball, born 1965)": dict(resolved_title="Mike Jones (basketball, born 1965)", born="1965-04-30"),
       "Mike Jones (basketball, born 1973)": dict(resolved_title="Mike Jones (basketball, born 1973)", born="1973-10-16"),
       "No Born": dict(resolved_title="No Born"), "No Born (coach)": dict(resolved_title="No Born")}


class SamePerson(unittest.TestCase):
    def test_redirect_pair_merges_to_the_current_id(self):
        r = reg({"1|2000-01": ["jay-wright"], "2|2025-26": ["jay-wright-basketball"]},
                [coach("jay-wright", "Jay Wright", "1961-12-24"), coach("jay-wright-basketball", "Jay Wright (basketball)")])
        moved, held = RG.moves(r, BIO)
        self.assertEqual(moved, {"jay-wright": "jay-wright-basketball"})
        self.assertEqual(held, [])

    def test_namesakes_with_their_own_articles_stay_apart(self):
        r = reg({"1|2000-01": ["mj65"], "2|2001-02": ["mj73"]},
                [coach("mj65", "Mike Jones (basketball, born 1965)"), coach("mj73", "Mike Jones (basketball, born 1973)")])
        self.assertEqual(RG.moves(r, BIO), ({}, []))

    def test_a_shared_season_is_held_not_merged(self):
        r = reg({"1|2000-01": ["jay-wright"], "2|2000-01": ["jay-wright-basketball"]},
                [coach("jay-wright", "Jay Wright"), coach("jay-wright-basketball", "Jay Wright (basketball)")])
        moved, held = RG.moves(r, BIO)
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "shares a season")

    def test_no_birthdate_on_the_article_is_held(self):
        r = reg({"1|2000-01": ["a"], "1|2001-02": ["b"]}, [coach("a", "No Born"), coach("b", "No Born (coach)")])
        moved, held = RG.moves(r, BIO)
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "no birthdate on the article")

    def test_remap_merges_the_two_coach_entries(self):
        text = json.dumps(dict(coaches={"a": coach("a", "Jay Wright", "1961-12-24", ("1",)), "b": coach("b", "Jay Wright (basketball)", None, ("2",))},
                               seasons={"1|2000-01": [dict(coach="a")]}, cts={"1|a": 1}))
        out = json.loads(RG.remap_text(text, {"a": "b"}), object_pairs_hook=RG._merge_pairs)
        self.assertEqual(list(out["coaches"]), ["b"])
        self.assertEqual(out["coaches"]["b"]["teams"], ["1", "2"])
        self.assertEqual(out["coaches"]["b"]["born"], "1961-12-24")
        self.assertEqual(out["seasons"]["1|2000-01"][0]["coach"], "b")
        self.assertEqual(out["cts"], {"1|b": 1})


class KeptCoachKeepsHisOwnFields(unittest.TestCase):
    """Dec 18 2026: the merged-away id's name won whenever it came first in the file (Mike White as "Michael White")."""
    def test_load_keeps_the_kept_coach_s_name(self):
        import tempfile
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "wiki"))
        coaches = {"michael-white": dict(id="michael-white", name="Michael White", wiki="Michael White (basketball)", born=None, teams=["1"]),
                   "mike-white": dict(id="mike-white", name="Mike White", wiki="Mike White (basketball)", born=None, teams=["2"])}
        seasons = {"1|2010-11": [dict(coach="michael-white")], "2|2011-12": [dict(coach="mike-white")], "2|2012-13": [dict(coach="mike-white")]}
        json.dump(dict(coaches=coaches, seasons=seasons), open(os.path.join(d, "registry.json"), "w"))
        json.dump({"Michael White (basketball)": dict(resolved_title="Mike White (basketball)"),
                   "Mike White (basketball)": dict(resolved_title="Mike White (basketball)", born="1977-01-01")},
                  open(os.path.join(d, "wiki", "coaches.json"), "w"))
        was = RG.OUT
        RG.OUT = d
        try:
            r = RG.load()
        finally:
            RG.OUT = was
        self.assertEqual(r["moved"], {"michael-white": "mike-white"})
        self.assertEqual(list(r["coaches"]), ["mike-white"])
        self.assertEqual(r["coaches"]["mike-white"]["name"], "Mike White")
        self.assertEqual(r["coaches"]["mike-white"]["wiki"], "Mike White (basketball)")
        self.assertEqual(r["coaches"]["mike-white"]["teams"], ["1", "2"])
        self.assertEqual(r["seasons"]["1|2010-11"][0]["coach"], "mike-white")
        self.assertEqual(RG.by_title(r["coaches"]), {"Mike White (basketball)": "mike-white", "Michael White (basketball)": "mike-white"})


class SeasonInfoboxTitlesGetABiography(unittest.TestCase):
    """B122: a coach the team-season infoboxes link by a title the program pages never use had no biography, so
    his two ids stayed two coaches (Jay Wright, "Jay Wright (coach)"; Frank Martin, "Frank Martin (basketball coach)")."""
    def test_parse_reads_the_infobox_titles(self):
        import tempfile
        import wiki as W
        d = tempfile.mkdtemp()
        json.dump({"222": {"2004-05": dict(coach="Jay Wright", coach_title="Jay Wright (coach)")}}, open(os.path.join(d, "seasons.json"), "w"))
        saved = W.OUT, W.cached_title, W.parse_bio, W.programs
        W.OUT = d
        W.cached_title = lambda t: dict(requested=t, resolved="Jay Wright", wikitext="{{Infobox}}")
        W.parse_bio = lambda t, rec: dict(name="Jay Wright", resolved_title=rec["resolved"], born="1961-12-24", stints=[])
        W.programs = lambda: {"222": dict(name="Villanova", full="Villanova Wildcats")}
        try:
            out = W.parse_coaches({})
            self.assertEqual(out["Jay Wright (coach)"]["resolved_title"], "Jay Wright")
            W.cached_title = lambda t: None
            self.assertEqual(W.unfetched_from({}), ["Jay Wright (coach)"])
        finally:
            W.OUT, W.cached_title, W.parse_bio, W.programs = saved


class SameBirthdate(unittest.TestCase):
    """B335: the registry's real rows. ESPN's 2026-27 line gives Penny Hardaway his formal name."""

    def reg(self, **formal):
        co = {"penny-hardaway": dict(id="penny-hardaway", name="Penny Hardaway", wiki="Penny Hardaway", born="1971-07-18", espn=None, teams=["235"]),
              "anfernee-hardaway-235": dict(dict(id="anfernee-hardaway-235", name="Anfernee Hardaway", wiki=None, born="1971-07-18", espn="71530", teams=["235"]), **formal)}
        return dict(coaches=co, names={"235": dict(name="Memphis", full="Memphis Tigers")}, who={"2026-27": {"1": {"235": "anfernee-hardaway-235"}}},
                    seasons={"235|2025-26": [dict(name="Penny Hardaway", coach="penny-hardaway")], "235|2026-27": [dict(name="Anfernee Hardaway", coach="anfernee-hardaway-235")]})

    def test_one_man_one_card(self):
        import registry as RG
        r = self.reg()
        moved, _ = RG.moves(r, {})
        self.assertEqual(moved, {"anfernee-hardaway-235": "penny-hardaway"})
        r = RG.apply_moves(r, moved)
        self.assertEqual((r["seasons"]["235|2026-27"][0]["coach"], r["who"]["2026-27"]["1"]["235"]), ("penny-hardaway",) * 2)
        self.assertEqual((r["coaches"]["penny-hardaway"]["name"], r["coaches"]["penny-hardaway"]["espn"]), ("Penny Hardaway", "71530"))

    def test_only_with_the_whole_birthdate_the_surname_and_no_shared_season(self):
        import registry as RG
        self.assertEqual(RG.born_moves(self.reg(born="1971")), {})                      # made up: a year alone
        self.assertEqual(RG.born_moves(self.reg(name="Anfernee Hathaway")), {})         # made up: another surname
        r = self.reg()
        r["seasons"]["235|2025-26"].append(dict(name="Anfernee Hardaway", coach="anfernee-hardaway-235"))      # made up: two men that season
        self.assertEqual(RG.born_moves(r), {})


if __name__ == "__main__":
    unittest.main()
