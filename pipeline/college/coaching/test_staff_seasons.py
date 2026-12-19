"""B124: a staff season both the team-season infobox and the biography list is one season."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as B  # noqa: E402
import modules as MD  # noqa: E402

HEADS = {("2007-08", "clem"): ["purnell"], ("2004-05", "akron"): ["dambrot"], ("2005-06", "akron"): ["dambrot"]}
STINTS = {"smart": [("2007-08", "clem", "assistant", "infobox"), ("2007-08", "clem", "assistant", "biography"),
                    ("2004-05", "akron", "assistant", "infobox"), ("2005-06", "akron", "assistant", "infobox")]}


class StaffSeasons(unittest.TestCase):
    def test_a_season_two_sources_list_is_one_season(self):
        self.assertEqual(B.staff_seasons_before(STINTS["smart"], "2009-10"), 3)

    def test_the_mentor_is_the_head_coach_of_the_most_seasons(self):
        m = MD.suggest_mentors(STINTS, lambda s, t: HEADS.get((s, t), []), {"smart": "2009-10"})["smart"]
        self.assertEqual((m["mentor"], m["seasons"], m["tie"]), ("dambrot", 2, False))
        self.assertEqual(m["under"][1][:2], ["purnell", 1])

    def test_the_gate_stops_a_page_whose_count_is_not_its_list(self):
        doc = dict(id="x", bio=dict(first_hc="2009-10", assistant_seasons_before=4),
                   assistant=[dict(season="2007-08"), dict(season="2007-08"), dict(season="2004-05"), dict(season="2005-06")], lineage={})
        with self.assertRaises(SystemExit):
            B.staff_counts_hold(doc)
        doc["bio"]["assistant_seasons_before"] = 3
        B.staff_counts_hold(doc)


if __name__ == "__main__":
    unittest.main()
