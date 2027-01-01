"""Tests for B342 (the NET rank on the right school) and B343 (the 2026 recruiting class).

    python3 -W ignore pipeline/college/test_b342_b343.py

test_net_2026-12-20.json is real: the NCAA's table and our teams' records on one day. The rest is made up."""
import contextlib
import json
import os
import sys
import tempfile
import time
import unittest
from collections import defaultdict
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "basketball"))
import identity as ID  # noqa: E402
import netrank as NR  # noqa: E402
import ratings as RT  # noqa: E402

DAY = json.load(open(os.path.join(HERE, "test_net_2026-12-20.json")))
NET = [{"School": s, "Rank": str(r), "Record": rec, "Conf": c} for s, r, rec, c in DAY["net"]]
TEAMS = {t: v[0] for t, v in DAY["teams"].items()}


class B342(unittest.TestCase):
    def setUp(self):
        self.got, self.miss = NR.match(NET, TEAMS)
        self.school = {int(r["Rank"]): r for r in NET}

    def test_every_team_has_one_school_s_rank(self):
        self.assertEqual((len(TEAMS), len(self.got), self.miss), (365, 365, []))
        self.assertEqual(sorted(self.got.values()), list(range(1, 366)))

    def test_the_ncaa_s_own_record_is_the_team_s_record(self):
        # proof by something other than the name. LSU (an exact name) is a win apart in the two sources
        off = [TEAMS[t] for t, n in self.got.items() if self.school[n]["Record"] != DAY["teams"][t][2]]
        self.assertEqual(off, ["LSU"])

    def test_the_ncaa_s_leagues_are_ours(self):
        a, b = defaultdict(set), defaultdict(set)
        for t, n in self.got.items():
            a[self.school[n]["Conf"]].add(DAY["teams"][t][1])
            b[DAY["teams"][t][1]].add(self.school[n]["Conf"])
        self.assertTrue(all(len(v) == 1 for v in list(a.values()) + list(b.values())))

    def test_the_19_that_were_wrong_or_blank(self):
        want = {"Western Kentucky": 92, "Eastern Kentucky": 277, "Eastern Michigan": 163, "Cal State Northridge": 191, "Charleston Southern": 233, "Central Michigan": 249,
                "Western Illinois": 334, "Eastern Illinois": 350, "Mississippi Valley State": 337, "Western Carolina": 235, "Cal State Bakersfield": 151, "Northern Illinois": 122,
                "Pennsylvania": 148, "East Tennessee State": 178, "Florida Gulf Coast": 195, "SE Louisiana": 232, "Southern": 330, "UL Monroe": 331}
        got = {TEAMS[t]: n for t, n in self.got.items()}
        self.assertEqual({k: got.get(k) for k in want}, want)
        self.assertEqual(self.got["2900"], 158)                                     # St. Thomas

    def test_a_school_with_no_certain_match_has_no_rank(self):
        rows = [dict(r, School="Eastern Kent." if r["School"] == "Eastern Ky." else r["School"]) for r in NET]
        got, miss = NR.match(rows, TEAMS)
        self.assertEqual((miss, "2198" in got, len(got)), (["Eastern Kent."], False, 364))
        self.assertEqual(NR.match(NET + [{"School": "Duke", "Rank": "400"}], TEAMS)[0].get("150"), None)     # two Dukes

    def test_a_table_that_mostly_fails_leaves_the_last_copy(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "ref"))
        os.makedirs(os.path.join(d, "test"))
        p = os.path.join(d, "ref", "net-test.json")
        with open(p, "w") as fh:
            fh.write('{"150": 3}')
        with open(os.path.join(d, "test", "ids.json"), "w") as fh:
            json.dump({"teams": {t: {"loc": n, "conf": "1"} for t, n in TEAMS.items()}}, fh)
        with mock.patch.object(NR.CC, "HOME", d), mock.patch.object(NR.SZ, "OUT", d):
            with mock.patch.object(NR.F, "nget", lambda path: {"data": NET[:300]}), self.assertRaises(SystemExit):
                NR.fetch("test")
            self.assertEqual(json.load(open(p)), {"150": 3})
            with mock.patch.object(NR.F, "nget", lambda path: {"data": NET}):
                NR.fetch("test")
            self.assertEqual(len(json.load(open(p))), 365)


def recruit(name, school, rank, link=None):
    return {"name": name, "committedTo": {"id": school} if school else None, "ranking": rank, "stars": 5, "rating": 1, "school": "Some High", "year": 2026, "position": "SF", "athleteId": link}


MEN = {"1": ("Tyran Test", "K", 1), "2": ("Senior Same", "K", 4), "3": ("Two Men", "K", 1), "4": ("Two Men", "K", 1), "5": ("Un Ranked", "K", 1), "6": ("Tyran Test", "D", 1)}
CLASS_2026 = [recruit("Tyran Test", 131, 1), recruit("Senior Same", 131, 2), recruit("Two Men", 131, 3), recruit("Not Committed", None, 4)]


@contextlib.contextmanager
def files(rows, men=MEN):
    d = tempfile.mkdtemp()
    for x in ("ref", "identity", "rebuilt/2026-27"):
        os.makedirs(os.path.join(d, x))
    dump = lambda v, *p: json.dump(v, open(os.path.join(d, *p), "w"))  # noqa: E731
    dump(rows, "ref", "recruits-2026.json")
    dump([{"teamId": 131, "teamSourceId": "K", "players": []}, {"teamId": 9, "teamSourceId": "D", "players": []}], "ref", "roster-2027.json")
    dump({"names": {e: v[0] for e, v in men.items()}, "pos": {}, "teams": {}}, "rebuilt/2026-27", "ids.json")
    pd.DataFrame([dict(eid=e, team=v[1], min=10.0, sec=600.0) for e, v in men.items()]).to_pickle(os.path.join(d, "rebuilt/2026-27", "pg.pkl"))
    with mock.patch.object(ID, "REF", os.path.join(d, "ref")), mock.patch.object(ID, "OUT", os.path.join(d, "identity")), mock.patch.object(ID.SZ, "OUT", os.path.join(d, "rebuilt")), \
            mock.patch.object(ID.CC, "HOME", d), mock.patch.object(ID, "fetch_bio", lambda *a, **k: None), mock.patch.object(ID, "load_bio", lambda s, e: {}), \
            mock.patch.object(ID, "current_exp", lambda log=print: {e: v[2] for e, v in men.items()}), mock.patch.object(ID, "match_torvik", lambda *a, **k: ({}, {})):
        yield d


def ranks(d):
    return {e: (r["rec"] or {}).get("rank") for e, r in json.load(open(os.path.join(d, "identity", "2026-27.json"))).items()}


class B343(unittest.TestCase):
    def test_a_class_cbbd_has_not_linked_joins_on_name_and_school(self):
        with files(CLASS_2026) as d:
            ID.build(["2026-27"], log=lambda m: None)
            # No. 1 found; not a senior of that name, not one of two men of that name, not a namesake at another school
            self.assertEqual(ranks(d), {"1": 1, "2": None, "3": None, "4": None, "5": None, "6": None})

    def test_a_linked_class_is_joined_by_its_links_alone(self):
        with files([dict(r, athleteId=70 + i) for i, r in enumerate(CLASS_2026)]):
            self.assertEqual(ID.recruits_by_name("2026-27"), {})

    def test_a_class_that_did_not_join_stops_the_build(self):
        men = {str(i): (f"Man N{i}", "K", 1) for i in range(300)}
        with files(CLASS_2026, men) as d:
            with self.assertRaises(SystemExit):
                ID.build(["2026-27"], log=lambda m: None)
            self.assertFalse(os.path.exists(os.path.join(d, "identity", "2026-27.json")))

    def test_the_class_is_asked_for_weekly_until_linked(self):
        asked = []

        def get(path, **q):
            asked.append(q.get("year"))
            return CLASS_2026, 900
        for days, link, want in ((8, None, [2026]), (6, None, []), (8, 5, [])):
            asked.clear()
            with files([dict(r, athleteId=link) for r in CLASS_2026]) as d, mock.patch.object(ID.CC, "get", get):
                for y in list(range(2010, 2026)) + [2027]:
                    json.dump([], open(os.path.join(d, "ref", f"recruits-{y}.json"), "w"))
                p = os.path.join(d, "ref", "recruits-2026.json")
                os.utime(p, (time.time() - days * 86400,) * 2)
                ID.cbbd_refs(["2026-27"], log=lambda m: None)
                self.assertEqual(asked, want, (days, link))

    def test_a_failed_ask_leaves_the_last_copy(self):
        with files(CLASS_2026) as d, mock.patch.object(ID.CC, "get", side_effect=RuntimeError("down")):
            for y in list(range(2010, 2026)) + [2027]:
                json.dump([], open(os.path.join(d, "ref", f"recruits-{y}.json"), "w"))
            p = os.path.join(d, "ref", "recruits-2026.json")
            os.utime(p, (time.time() - 30 * 86400,) * 2)
            ID.cbbd_refs(["2026-27"], log=lambda m: None)
            self.assertEqual(len(json.load(open(p))), 4)


class ClassOf2012(unittest.TestCase):
    """A finished class CBBD never linked: the men who first played a year after or a year before it, too."""
    NAMES = {"red": "Red Shirt", "listed": "Listed Early", "early": "Early Arrival", "a": "Two Men", "b": "Two Men", "old": "Older Man", "fr": "True Freshman",
             "late": "Two Late", "other": "Other School"}
    PLAYED = {"2010-11": {"old": "K"}, "2011-12": {"early": "K", "a": "K"}, "2012-13": {"old": "K", "early": "K", "fr": "K"},
              "2013-14": {"red": "K", "listed": "K", "b": "K", "fr": "K", "other": "D"}, "2014-15": {"late": "K", "red": "K"}}
    SPAN = {"red": (2014, 2015), "listed": (2013, 2014), "early": (2012, 2013), "a": (2012, 2012), "b": (2014, 2014), "old": (2011, 2013), "fr": (2013, 2014), "late": (2015, 2015), "other": (2014, 2014)}

    def near(self, season, link=None, final="2025-26"):
        d = tempfile.mkdtemp()
        rows = [recruit(n, 131, i + 1, link) for i, n in enumerate(sorted(set(self.NAMES.values())))]
        for y in (2011, 2012, 2013):
            json.dump(rows if y == 2012 else [recruit("Linked Man", 131, 1, 5)], open(os.path.join(d, f"recruits-{y}.json"), "w"))
            json.dump([{"teamId": 131, "teamSourceId": "K", "players": []}], open(os.path.join(d, f"roster-{y + 1}.json"), "w"))
        keys = lambda s: {e: (t, "".join(ID.words(self.NAMES[e]))) for e, t in self.PLAYED.get(s, {}).items()}  # noqa: E731
        with mock.patch.object(ID, "REF", d), mock.patch.object(ID.CF, "LAST_FINAL", final):
            return {e: r["name"] for e, r in ID.near_recruits(season, self.SPAN, keys).items()}

    def test_a_redshirt_and_an_early_arrival_have_their_rank(self):
        self.assertEqual(self.near("2013-14"), {"red": "Red Shirt", "listed": "Listed Early"})     # not one of two men, not another school
        self.assertEqual(self.near("2011-12"), {"early": "Early Arrival"})
        self.assertEqual(self.near("2012-13"), {"fr": "True Freshman"})                            # not a man who played before

    def test_no_one_two_years_off(self):
        self.assertEqual((self.near("2014-15"), self.near("2010-11")), ({}, {}))

    def test_a_linked_class_and_a_class_in_its_first_season_are_left_alone(self):
        for s in ("2011-12", "2012-13", "2013-14"):
            self.assertEqual(self.near(s, link=5), {})
            self.assertEqual(self.near(s, final="2011-12"), {})


class LeftD1(unittest.TestCase):
    def test_a_team_two_seasons_gone_has_no_last_season(self):
        """North Alabama: rated in 2010-11, its next Division I game on file in 2014-15."""
        d = tempfile.mkdtemp()
        row = lambda gp: dict(adjo=90.0, adjd=110.0, net=-20.0, tempo=66.0, gp=gp)  # noqa: E731
        rated = {"2017-18": {"duke": row(30.0), "ivy": row(25.0), "una": row(0.0)}, "2018-19": {"duke": row(31.0), "ivy": row(0.0), "una": row(0.0), "new": row(0.0)}}
        for s, teams in rated.items():
            json.dump({"lg": 100.0, "lt": 68.0, "teams": teams}, open(os.path.join(d, f"{s}.json"), "w"))
        with mock.patch.object(RT, "OUT", d), mock.patch.object(RT.SZ, "OUT", d):
            self.assertEqual(set(RT.prior_for("2019-20", None)), {"duke", "ivy", "new"})      # one season off is kept
            os.remove(os.path.join(d, "2017-18.json"))
            self.assertEqual(set(RT.prior_for("2019-20", None)), {"duke", "ivy", "una", "new"})  # nothing known: as before


if __name__ == "__main__":
    unittest.main()
