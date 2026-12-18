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


if __name__ == "__main__":
    unittest.main()
