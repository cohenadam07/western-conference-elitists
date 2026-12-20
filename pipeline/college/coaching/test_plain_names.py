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
    State; Howard's 2026-27 is "Kenneth Blakeney" beside Kenny Blakeney's 2019-20 to 2025-26; Lehigh's "Brett Reed"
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


if __name__ == "__main__":
    unittest.main()
