"""B125: a coach a program's list names once without a link is the linked coach of that name there, and only then."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry as RG  # noqa: E402


def coach(cid, name, wiki=None, teams=("119",), born=None):
    return dict(id=cid, name=name, wiki=wiki, born=born, espn=None, teams=list(teams))


def reg(rows, coaches, names=None):
    return dict(coaches={c["id"]: c for c in coaches}, seasons={k: [dict(coach=c) for c in v] for k, v in rows.items()},
                names=names or {"119": {"name": "Towson"}, "2492": {"name": "Pepperdine"}, "2542": {"name": "Savannah State"}})


def tenure(cid, team, first, last):
    return {f"{team}|{y}-{str(y + 1)[2:]}": [cid] for y in range(first, last + 1)}


SKERRY = coach("pat-skerry", "Pat Skerry", "Pat Skerry")


class PlainNames(unittest.TestCase):
    def test_first_season_and_season_in_progress_join_his_card(self):
        # Towson: 2011-12 and 2026-27 plain, 2012-13 to 2025-26 linked (the published registry, Dec 20 2026)
        rows = {**tenure("pat-skerry", "119", 2012, 2025), "119|2011-12": ["pat-skerry-119"], "119|2026-27": ["pat-skerry-119"]}
        r = reg(rows, [SKERRY, coach("pat-skerry-119", "Pat Skerry")])
        self.assertEqual(RG.moves(r, {}), ({"pat-skerry-119": "pat-skerry"}, []))

    def test_far_season_inside_his_biography_joins(self):
        # Marty Wilson: Pepperdine's interim in 1995-96, his own tenure 2011-12 to 2017-18
        rows = {**tenure("marty-wilson-basketball", "2492", 2011, 2017), "2492|1995-96": ["marty-wilson-2492"]}
        bio = {"Marty Wilson (basketball)": dict(stints=[dict(team="Pepperdine (interim HC)", role="head", **{"from": 1996, "to": 1996}),
                                                        dict(team="Pepperdine", role="head", **{"from": 2011, "to": 2018})])}
        r = reg(rows, [coach("marty-wilson-basketball", "Marty Wilson", "Marty Wilson (basketball)", ("2492",)),
                       coach("marty-wilson-2492", "Marty Wilson", None, ("2492",))])
        self.assertEqual(RG.moves(r, bio)[0], {"marty-wilson-2492": "marty-wilson-basketball"})

    def test_far_season_without_a_biography_is_held(self):
        rows = {**tenure("marty-wilson-basketball", "2492", 2011, 2017), "2492|1995-96": ["marty-wilson-2492"]}
        r = reg(rows, [coach("marty-wilson-basketball", "Marty Wilson", "Marty Wilson (basketball)", ("2492",)),
                       coach("marty-wilson-2492", "Marty Wilson", None, ("2492",))])
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "seasons far from his, and not in his biography")

    def test_a_biography_stint_at_another_program_does_not_count(self):
        rows = {**tenure("marty-wilson-basketball", "2492", 2011, 2017), "2492|1995-96": ["marty-wilson-2492"]}
        bio = {"Marty Wilson (basketball)": dict(stints=[dict(team="Utah", role="head", **{"from": 1990, "to": 2000})])}
        r = reg(rows, [coach("marty-wilson-basketball", "Marty Wilson", "Marty Wilson (basketball)", ("2492",)),
                       coach("marty-wilson-2492", "Marty Wilson", None, ("2492",))])
        self.assertEqual(RG.moves(r, bio)[0], {})

    def test_an_unbroken_run_next_to_his_tenure_joins(self):
        # Savannah State: John Williams plain 1990-91 to 1993-94, linked 1994-95
        rows = {**tenure("john-williams-2542", "2542", 1990, 1993), **tenure("john-williams-basketball-coach", "2542", 1994, 1994)}
        r = reg(rows, [coach("john-williams-basketball-coach", "John Williams", "John Williams (basketball coach)", ("2542",)),
                       coach("john-williams-2542", "John Williams", None, ("2542",))])
        self.assertEqual(RG.moves(r, {})[0], {"john-williams-2542": "john-williams-basketball-coach"})

    def test_a_run_broken_by_years_is_held(self):
        rows = {**tenure("john-williams-2542", "2542", 1960, 1963), **tenure("john-williams-basketball-coach", "2542", 1994, 1994)}
        r = reg(rows, [coach("john-williams-basketball-coach", "John Williams", "John Williams (basketball coach)", ("2542",)),
                       coach("john-williams-2542", "John Williams", None, ("2542",))])
        self.assertEqual(RG.moves(r, {})[0], {})

    def test_two_linked_namesakes_at_the_team_are_held(self):
        rows = {**tenure("pat-skerry", "119", 2012, 2014), **tenure("pat-skerry-2", "119", 1980, 1982), "119|2011-12": ["pat-skerry-119"]}
        r = reg(rows, [SKERRY, coach("pat-skerry-2", "Pat Skerry", "Pat Skerry (born 1930)"), coach("pat-skerry-119", "Pat Skerry")])
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "two linked coaches of the name at the team")

    def test_a_shared_season_is_held(self):
        # a record for each in the shared season: two men of one name split it, so B164's join holds it too
        rows = {**tenure("pat-skerry", "119", 2012, 2014), "119|2013-14": ["pat-skerry", "pat-skerry-119"]}
        r = reg(rows, [SKERRY, coach("pat-skerry-119", "Pat Skerry")])
        for row, (w, l) in zip(r["seasons"]["119|2013-14"], ((10, 5), (6, 9))):
            row.update(w=w, l=l)
        moved, held = RG.moves(r, {})
        self.assertEqual(moved, {})
        self.assertEqual(held[0]["why"], "shares a season")

    def test_a_shared_season_with_one_record_is_the_list_and_the_article_giving_it_twice(self):
        # B164: the plain row only repeats a season of his, with no record of its own
        rows = {**tenure("pat-skerry", "119", 2012, 2014), "119|2013-14": ["pat-skerry", "pat-skerry-119"]}
        r = reg(rows, [SKERRY, coach("pat-skerry-119", "Pat Skerry")])
        r["seasons"]["119|2013-14"][0].update(w=10, l=5)
        self.assertEqual(RG.moves(r, {})[0], {"pat-skerry-119": "pat-skerry"})

    def test_same_name_at_another_team_stays_apart(self):
        rows = {**tenure("pat-skerry", "119", 2012, 2014), "2542|2011-12": ["pat-skerry-2542"]}
        r = reg(rows, [SKERRY, coach("pat-skerry-2542", "Pat Skerry", None, ("2542",))])
        self.assertEqual(RG.moves(r, {}), ({}, []))

    def test_goes_to_the_id_a_linked_merge_keeps(self):
        # Jay Wright: two linked titles for one man (B108); a plain row at Villanova goes to the id kept
        BIO = {"Jay Wright": dict(resolved_title="Jay Wright", born="1961-12-24"),
               "Jay Wright (basketball)": dict(resolved_title="Jay Wright", born="1961-12-24")}
        names = {"222": {"name": "Villanova"}}
        rows = {**tenure("jay-wright", "222", 2001, 2010), **tenure("jay-wright-basketball", "222", 2011, 2021), "222|2000-01": ["jay-wright-222"]}
        r = reg(rows, [coach("jay-wright", "Jay Wright", "Jay Wright", ("222",), "1961-12-24"),
                       coach("jay-wright-basketball", "Jay Wright", "Jay Wright (basketball)", ("222",)),
                       coach("jay-wright-222", "Jay Wright", None, ("222",))], names)
        moved, held = RG.moves(r, BIO)
        self.assertEqual(moved, {"jay-wright": "jay-wright-basketball", "jay-wright-222": "jay-wright-basketball"})
        self.assertEqual(held, [])

    def test_applied_the_card_keeps_the_linked_coach(self):
        rows = {**tenure("pat-skerry", "119", 2012, 2025), "119|2026-27": ["pat-skerry-119"]}
        r = reg(rows, [dict(SKERRY, born="1969-11-01"), coach("pat-skerry-119", "Pat Skerry")])
        out = RG.apply_moves(json.loads(json.dumps(r)), RG.moves(r, {})[0])
        self.assertEqual(sorted(out["coaches"]), ["pat-skerry"])
        self.assertEqual(out["coaches"]["pat-skerry"]["wiki"], "Pat Skerry")
        self.assertEqual(out["seasons"]["119|2026-27"][0]["coach"], "pat-skerry")


class Published(unittest.TestCase):
    """The published registry (the Mac's copy) and the cloud's biographies: the 29 pairs of Dec 20 2026 join."""

    def test_published_pairs(self):
        out = RG.OUT
        p, b = os.path.join(out, "registry.json"), os.path.join(out, "wiki", "coaches.json")
        if not (os.path.exists(p) and os.path.exists(b)):
            self.skipTest("no registry on this machine")
        reg = json.load(open(p))
        moved, held = RG.moves(reg, json.load(open(b)))
        plain = {k: v for k, v in moved.items() if not reg["coaches"][k].get("wiki")}
        for k, v in {"pat-skerry-119": "pat-skerry", "henry-bibby-30": "henry-bibby", "greg-gard-275": "greg-gard",
                     "steve-fisher-130": "steve-fisher-american-basketball-coach", "marty-wilson-2492": "marty-wilson-basketball"}.items():
            self.assertEqual(plain.get(k), v, k)
        self.assertFalse([h for h in held if h["why"] in ("two linked coaches of the name at the team",)])


class OtherFormsOfHisName(unittest.TestCase):
    """B169: the registry's own pairs (Dec 20 2026). Colorado's list names "Frosty Cox" plain for 1938-39 to 1949-50
    beside the linked "Forrest Cox" (title "Frosty Cox") for ten other seasons, and his "teams" list gives only Montana;
    Howard's 2026-27 is "Kenneth Blakeney" beside Kenny Blakeney's 2019-20 to 2025-26; Lehigh's "Brett Reed"
    links a title with no biography beside "Brett Reed (basketball)", head coach there since 2007."""

    def test_the_name_his_own_title_gives(self):
        rows = {**tenure("frosty-cox", "38", 1935, 1937), **tenure("frosty-cox-38", "38", 1938, 1949), **tenure("frosty-cox", "149", 1953, 1961)}
        r = reg(rows, [coach("frosty-cox", "Forrest Cox", "Frosty Cox", ("149",)), coach("frosty-cox-38", "Frosty Cox", None, ("38",))])
        self.assertEqual(RG.moves(r, {"Frosty Cox": dict(stints=[])})[0], {"frosty-cox-38": "frosty-cox"})

    def test_a_given_name_b164_reads_as_his(self):
        rows = {**tenure("kenny-blakeney", "47", 2019, 2025), **tenure("kenneth-blakeney-47", "47", 2026, 2026)}
        r = reg(rows, [coach("kenny-blakeney", "Kenny Blakeney", "Kenny Blakeney", ("47",)), coach("kenneth-blakeney-47", "Kenneth Blakeney", None, ("47",))])
        self.assertEqual(RG.moves(r, {"Kenny Blakeney": dict(stints=[])})[0], {"kenneth-blakeney-47": "kenny-blakeney"})

    def test_a_father_is_not_his_son(self):
        rows = {**tenure("kermit-davis", "344", 1972, 1975), **tenure("kermit-davis-sr-344", "344", 1970, 1971)}
        r = reg(rows, [coach("kermit-davis", "Kermit Davis", "Kermit Davis", ("344",)), coach("kermit-davis-sr-344", "Kermit Davis Sr", None, ("344",))])
        self.assertEqual(RG.moves(r, {"Kermit Davis": dict(stints=[])})[0], {})

    def test_different_given_names_stay_two(self):
        rows = {**tenure("jon-perry", "2426", 2025, 2025), **tenure("john-perry-2426", "2426", 2026, 2026)}
        r = reg(rows, [coach("jon-perry", "Jon Perry", "Jon Perry", ("2426",)), coach("john-perry-2426", "John Perry", None, ("2426",))])
        self.assertEqual(RG.moves(r, {"Jon Perry": dict(stints=[])})[0], {})

    def test_a_title_with_no_biography_joins_the_one_with(self):
        rows = {**tenure("brett-reed-basketball", "2329", 2007, 2009), **tenure("brett-reed", "2329", 2010, 2010),
                **tenure("brett-reed-basketball", "2329", 2011, 2025), **tenure("brett-reed", "2329", 2026, 2026)}
        r = reg(rows, [coach("brett-reed-basketball", "Brett Reed", "Brett Reed (basketball)", ("2329",)), coach("brett-reed", "Brett Reed", "Brett Reed", ("2329",))])
        self.assertEqual(RG.moves(r, {"Brett Reed (basketball)": dict(stints=[])})[0], {"brett-reed": "brett-reed-basketball"})
        self.assertEqual(RG.moves(r, {"Brett Reed (basketball)": dict(stints=[]), "Brett Reed": dict(stints=[])})[0], {})   # both read: two articles


class SeasonsInHisArticle(unittest.TestCase):
    """B177: the registry's own seasons and the cloud's biographies (Dec 20 2026). A season his own article gives him
    at that team, under another form of his name on an id with no biography, is his."""
    NAMES = {"2065": {"name": "Bethune-Cookman"}, "204": {"name": "Oregon State"}, "2426": {"name": "Navy"},
             "2539": {"name": "San Francisco"}, "2351": {"name": "Loyola Marymount"}}

    def reg(self, rows, coaches):
        r = reg(rows, coaches, self.NAMES)
        for k, v in rows.items():
            for x, (cid, name) in zip(r["seasons"][k], v):
                x.update(coach=cid, name=name)
        return r

    def test_clifford_reed(self):
        # Bethune-Cookman 2002-03 to 2009-10 "Clifford Reed Jr." on the id of Oregon State's 1910-11 Clifford Reed,
        # whose title has no article; Clifford Reed's own article: Bethune-Cookman's head coach 2002 to 2011
        rows = {"204|1910-11": [("clifford-reed-basketball-coach", "Clifford Reed")], "2065|2010-11": [("clifford-reed", "Clifford Reed")]}
        rows.update({f"2065|{y}-{str(y + 1)[2:]}": [("clifford-reed-basketball-coach", "Clifford Reed Jr.")] for y in range(2002, 2010)})
        r = self.reg(rows, [coach("clifford-reed", "Clifford Reed", "Clifford Reed", ("2065",)),
                            coach("clifford-reed-basketball-coach", "Clifford Reed", "Clifford Reed (basketball coach)", ("204", "2065"))])
        bio = {"Clifford Reed": dict(stints=[dict(team="Bethune\u2013Cookman (asst.)", role="assistant", **{"from": 1998, "to": 2002}),
                                             dict(team="Bethune\u2013Cookman", role="head", **{"from": 2002, "to": 2011})])}
        whole, part = RG.stint_rows(r, bio)
        self.assertEqual(whole, {})                                                    # Oregon State's man keeps 1910-11
        self.assertEqual([(k[-7:], x, y) for k, x, y in part][:1], [("2002-03", "clifford-reed-basketball-coach", "clifford-reed")])
        self.assertEqual(len(part), 8)

    def test_jon_perry(self):
        # Navy 2026-27: ESPN's "John Perry"; Jon Perry's article: Navy's head coach 2025 to present
        r = self.reg({"2426|2025-26": [("jon-perry", "Jon Perry")], "2426|2026-27": [("john-perry-2426", "John Perry")]},
                     [coach("jon-perry", "Jon Perry", "Jon Perry", ("2426",)), coach("john-perry-2426", "John Perry", None, ("2426",))])
        bio = {"Jon Perry": dict(stints=[dict(team="Navy (associate HC)", role="assistant", **{"from": 2020, "to": 2025}),
                                         dict(team="Navy", role="head", **{"from": 2025, "to": 2027})])}
        self.assertEqual(RG.stint_rows(r, bio), ({"john-perry-2426": "jon-perry"}, []))

    def test_a_school_under_two_names(self):
        # Jimmy Needles: "St. Ignatius (CA) / San Francisco" 1923 to 1931 and San Francisco 1942 to 1944, ten seasons
        # as "James Needles" on an id of that title with no article
        rows = {f"2539|{y}-{str(y + 1)[2:]}": [("james-needles", "James Needles")] for y in list(range(1923, 1931)) + [1942, 1943]}
        rows.update({f"2351|{y}-{str(y + 1)[2:]}": [("jimmy-needles", "Jimmy Needles")] for y in range(1936, 1940)})
        r = self.reg(rows, [coach("jimmy-needles", "Jimmy Needles", "Jimmy Needles", ("2351",)),
                            coach("james-needles", "James Needles", "James Needles", ("2539",))])
        bio = {"Jimmy Needles": dict(stints=[dict(team="St. Ignatius (CA) / San Francisco", role="head", **{"from": 1923, "to": 1931}),
                                             dict(team="Loyola (CA)", role="head", **{"from": 1936, "to": 1940}),
                                             dict(team="San Francisco", role="head", **{"from": 1942, "to": 1944})])}
        self.assertEqual(RG.stint_rows(r, bio), ({"james-needles": "jimmy-needles"}, []))

    def test_a_season_he_spent_at_another_school_stays(self):
        # Iowa's "John Griffith": 1906-07 (5-5), 1908-09 (8-7), 1909-10 (11-3) on a title with no article; John G.
        # Griffith's article: Idaho 1905 to 1907 (1906-07, 2-2), Iowa 1908 to 1910. Two Iowa seasons are his; 1906-07 is not
        self.NAMES.update({"2294": {"name": "Iowa"}, "70": {"name": "Idaho"}})
        rows = {"2294|1906-07": [("john-griffith-basketball", "John Griffith")], "2294|1908-09": [("john-griffith-basketball", "John Griffith")],
                "2294|1909-10": [("john-griffith-basketball", "John Griffith")], "70|1906-07": [("john-g-griffith", "John G. Griffith")]}
        r = self.reg(rows, [coach("john-g-griffith", "John G. Griffith", "John G. Griffith", ("70",)),
                            coach("john-griffith-basketball", "John Griffith", "John Griffith (basketball)", ("2294",))])
        bio = {"John G. Griffith": dict(stints=[dict(team="Idaho", role="head", **{"from": 1905, "to": 1907}),
                                                dict(team="Iowa", role="head", **{"from": 1908, "to": 1910})])}
        whole, part = RG.stint_rows(r, bio)
        self.assertEqual(whole, {})
        self.assertEqual([k for k, _, _ in part], ["2294|1908-09", "2294|1909-10"])

    def test_an_id_with_its_own_article_stays(self):
        # Charles and Charlie Woollum: both titles have the article; moves() weighs those (B108)
        r = self.reg({"2729|1995-96": [("charlie-woollum", "Charlie Woollum")], "2729|1996-97": [("charles-woollum", "Charles Woollum")]},
                     [coach("charles-woollum", "Charles Woollum", "Charles Woollum", ("2729",)), coach("charlie-woollum", "Charlie Woollum", "Charlie Woollum", ("2729",))])
        self.NAMES["2729"] = {"name": "William & Mary"}
        st = dict(stints=[dict(team="William & Mary", role="head", **{"from": 1994, "to": 2000})])
        self.assertEqual(RG.stint_rows(r, {"Charles Woollum": st, "Charlie Woollum": st}), ({}, []))

    def test_a_season_outside_his_article_stays(self):
        # Mississippi State's Kermit Davis Sr: his son's article gives no Mississippi State stint
        r = self.reg({"344|1970-71": [("kermit-davis-sr", "Kermit Davis Sr.")], "2393|2002-03": [("kermit-davis", "Kermit Davis")]},
                     [coach("kermit-davis", "Kermit Davis", "Kermit Davis", ("2393",)), coach("kermit-davis-sr", "Kermit Davis Sr.", None, ("344",))])
        self.NAMES.update({"344": {"name": "Mississippi State"}, "2393": {"name": "Middle Tennessee"}})
        bio = {"Kermit Davis": dict(stints=[dict(team="Middle Tennessee", role="head", **{"from": 2002, "to": 2018})])}
        self.assertEqual(RG.stint_rows(r, bio), ({}, []))


if __name__ == "__main__":
    unittest.main()
