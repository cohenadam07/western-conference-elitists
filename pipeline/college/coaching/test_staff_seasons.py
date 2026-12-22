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


def st(team, title, a, b, role="assistant"):
    return {"team": team, "team_title": title, "from": a, "to": b, "role": role}


class LinkedOnce(unittest.TestCase):
    """B336: real stints from the men's own articles (cbcs-bundles wiki/coaches.json, Dec 21 2026)."""
    P = {"2250": dict(article="Gonzaga Bulldogs men's basketball"), "84": dict(article="Indiana Hoosiers men's basketball"),
         "8": dict(article="Arkansas Razorbacks men's basketball"), "193": dict(article="Miami RedHawks men's basketball"),
         "2390": dict(article="Miami Hurricanes men's basketball")}
    NAMES = {"2250": dict(name="Gonzaga"), "84": dict(name="Indiana"), "8": dict(name="Arkansas"), "193": dict(name="Miami (OH)"), "2390": dict(name="Miami")}

    def seasons(self, stints, playing=()):
        """The staff seasons build.assistant_stints() reads from one biography."""
        import json
        import tempfile
        was = B.OUT
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "wiki"))
            for f, x in (("programs", self.P), ("coaches", {"X": dict(name="X", resolved_title="X", stints=stints, playing=list(playing))})):
                with open(os.path.join(d, "wiki", f + ".json"), "w") as fh:
                    json.dump(x, fh)
            B.OUT = d
            try:
                co = {"x": dict(id="x", name="X", wiki="X")}
                return sorted((s, t) for s, t, _, _ in B.assistant_stints(dict(reg=dict(staff={}, names=self.NAMES, coaches=co)), co).get("x", []))
            finally:
                B.OUT = was

    def test_the_second_stint_at_a_school_has_no_link(self):
        got = self.seasons([st("Gonzaga (GA)", "Gonzaga Bulldogs men's basketball", 1989, 1990), st("Gonzaga (assistant)", None, 1990, 1999),
                            st("Gonzaga", None, 1999, 2027, "head")])                              # Mark Few
        self.assertEqual((len(got), got[0], got[-1]), (10, ("1989-90", "2250"), ("1998-99", "2250")))

    def test_the_link_is_on_his_playing_line(self):
        got = self.seasons([st("Indiana (assistant)", None, 1985, 1997)], [dict(team="Indiana", team_title="Indiana Hoosiers men's basketball")])   # Dan Dakich
        self.assertEqual((len(got), {t for _, t in got}), (12, {"84"}))

    def test_one_article_under_two_titles(self):
        self.assertEqual(self.seasons([st("Arkansas (assistant)", "Arkansas Razorbacks basketball", 1985, 1987)]), [("1985-86", "8"), ("1986-87", "8")])

    def test_a_place_in_the_name_stays(self):
        self.assertEqual(self.seasons([st("Miami (OH) (assistant)", None, 2000, 2001)]), [("2000-01", "193")])

    def test_not_another_sport_a_womens_staff_or_another_school(self):
        ga = st("Indiana (assistant)", None, 1985, 1986)                                          # made-up men from here
        self.assertEqual(self.seasons([ga, st("Purdue", "Purdue Boilermakers football", 1990, 1991, "head")]), [])
        self.assertEqual(self.seasons([st("Indiana (women's assistant)", None, 1985, 1986)]), [])
        self.assertEqual(self.seasons([ga, st("Indiana", "Indiana University of Pennsylvania", 1990, 1991, "head")]), [])


class ShortForms(unittest.TestCase):
    """B341: the jobs as the men's own infoboxes write them."""

    def test_the_role_in_brackets(self):
        import wiki as W
        for role, teams in (("assistant", ("Purdue (AHC)", "Valparaiso (SA)", "Northeast Louisiana (G.A.)", "Ohio (assist.)", "Kansas (asso. HC)", "Hope (assistant)")),
                            ("other", ("Quinnipiac (freshmen)", "Penn (JV)", "Jonesboro Aggies (second team)", "Queens ()", "Duke (women's)", "Purdue (video coordinator)")),
                            ("head", ("Kansas", "Manual HS (IN)", "Vincennes (interim HC)", "McPherson (co-HC)", "Air Force (men's)", "Miami (FL)", "Bethel (KS)"))):
            for t in teams:
                self.assertEqual(W.stint_role(t), role, t)

    def test_a_file_from_an_older_parse_is_read_again(self):
        import json
        import tempfile
        import registry as RG
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "coaches.json")
            with open(p, "w") as f:
                json.dump({"X": dict(stints=[st("Purdue (AHC)", None, 2004, 2005, "head"), st("Purdue", None, 2005, 2027, "head")])}, f)
            self.assertEqual([x["role"] for x in RG.biographies(p)["X"]["stints"]], ["assistant", "head"])


if __name__ == "__main__":
    unittest.main()
