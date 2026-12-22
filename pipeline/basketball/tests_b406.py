"""B406 (Dec 2026): ESPN's play-by-play is missing games in some seasons, and the page did not say so.

    python3 pipeline/basketball/tests_b406.py
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ext_config as XC  # noqa: E402

PAGE = open(os.path.join(HERE, "..", "..", "public", "basketball-savant.html"), encoding="utf-8").read()


def const(name):
    return json.loads(re.search(rf"\nconst {name}=(.*);\n", PAGE).group(1))


class MissingGames(unittest.TestCase):
    FAM = [m["key"] for m in XC.EXT_METRICS if m["fam"] == "pbp"]

    def test_the_page_says_what_the_config_says(self):
        short, keys = const("PBP_SHORT"), const("PBP_KEYS")
        self.assertEqual(set(short), set(XC.PBP_SHORT))
        for k in keys:
            for s in short:
                tail = " This count runs short." if k == "tech" else " This uses what is there."
                self.assertEqual(short[s] + tail, XC.pbp_short(k, s))
        self.assertEqual(set(keys), {k for k in self.FAM if XC.BY_KEY[k]["first"] < "2008"})

    def test_the_seasons(self):
        self.assertEqual(sorted(XC.PBP_SHORT), ["2002-03", "2003-04", "2004-05", "2005-06", "2006-07", "2007-08", "2015-16"])
        self.assertIsNone(XC.pbp_short("tech", "2019-20"), "every 2019-20 game has its plays")
        self.assertIsNone(XC.pbp_short("pts", "2003-04") if "pts" in XC.BY_KEY else None)
        self.assertEqual(XC.pbp_short("tech", "2003-04"),
                         "ESPN has no play-by-play for 14 and only part of it for 3 of the 1,189 games in 2003-04. This count runs short.")

    def test_every_play_by_play_stat_says_it_in_its_source(self):
        for k in self.FAM:
            m = XC.BY_KEY[k]
            self.assertEqual("missing or cut short in ESPN's feed" in m["source"], m["first"] < "2008", k)

    def test_the_explainer_prints_it(self):
        fn = PAGE[PAGE.index("\nfunction explHtml("):]
        self.assertIn("pbpShort(k,curSeason)", fn[:fn.index("\n}\n")])


if __name__ == "__main__":
    unittest.main()
