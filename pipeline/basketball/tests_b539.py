"""B539 and B540 (Dec 2026): the season in progress counted rebounds two ways.

"Share of team rebounds" divided a man's rebounds by every rebound his side had, the team's own included, so five men
shared 86% of them and everyone read about 14% low (Donovan Clingan 33.4%, about 40.5). Team ORB% and DRB% did the
opposite: the box's player rebounds only, beside finished seasons (the NBA's own tables) that count team rebounds, so
the league's ORB% seemed to fall from 30.5 to 27.3. Checked on the whole of 2025-26, rebuilt from ESPN's plays, against
the NBA's published numbers: 30 teams within 0.3 points (4.5 off on average before), 22 big men within 0.1 (4.5 before).

    python3 -W ignore pipeline/basketball/tests_b539.py
"""
import gzip
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cloud_refresh as C  # noqa: E402
import espn_shim as SH  # noqa: E402
import espn_tables as T  # noqa: E402

FF = {"measure_type_detailed_defense": "Four Factors"}
ADV = {"measure_type_detailed_defense": "Advanced"}


def shim(gid):
    g = json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", f"espn-{gid}.json.gz")))
    ids = {str(b["eid"]): int(b["eid"]) for b in g["players"]}
    t = T.SeasonTables("2025-26", [g], ids, {g["home"]: 1, g["away"]: 2}, {}, log=lambda *a: None)
    return SH.Shim("2025-26", t, None)


class Teams(unittest.TestCase):
    def test_det_chi_dec_3_2025(self):
        # the plays: Chicago 10 offensive rebounds by men and 5 by the team, Detroit 29 defensive and 3
        s = shim("251203004")
        x = s.t.team_games().set_index("TEAM")
        self.assertEqual([int(x.OREB["CHI"]), int(x.ALL_OREB["CHI"]), int(x.DREB["DET"]), int(x.ALL_DREB["DET"])], [10, 15, 29, 32])
        ff = s.b_LeagueDashTeamStats(FF, [0])[0].set_index("TEAM_ABBREVIATION")
        self.assertEqual((ff.OREB_PCT["CHI"], ff.OPP_OREB_PCT["DET"]), (round(15 / 47, 3), round(15 / 47, 3)))
        adv = s.b_LeagueDashTeamStats(ADV, [0])[0].set_index("TEAM_ABBREVIATION")
        self.assertEqual(adv.OREB_PCT["CHI"], ff.OREB_PCT["CHI"])
        self.assertAlmostEqual(adv.DREB_PCT["DET"], 1 - ff.OREB_PCT["CHI"], places=3)

    def test_the_counts_stay_the_box_score(self):
        s = shim("251203004")
        b = s.b_LeagueDashTeamStats({}, [0])[0].set_index("TEAM_ABBREVIATION")
        self.assertEqual((int(b.OREB["CHI"]), int(b.DREB["DET"])), (10, 29))


class Men(unittest.TestCase):
    def test_a_share_is_of_the_men_s_rebounds(self):
        s = shim("251203004")
        side = {}
        for st in s.t.parsed[0]["stints"]:
            for t, tl in st.t.items():
                side[t] = side.get(t, 0) + tl["preb"]
        self.assertEqual({t: int(v) for t, v in side.items()}, {"CHI": 42, "DET": 37})     # the box: 10 + 32, 8 + 29

    def test_five_men_share_all_of_it(self):
        for gid in ("251203004", "251118007", "401070716"):
            u = shim(gid).player_usage(None)
            self.assertAlmostEqual(float((u.PCT_REB * u.MIN).sum() / u.MIN.sum()), 0.2, delta=0.005, msg=gid)


class Gate(unittest.TestCase):
    def run_gate(self, s):
        out = []
        C.rebounds_gate(s, out.append)
        return out

    def test_passes_now(self):
        self.assertEqual(self.run_gate(shim("251203004")), [])

    def test_catches_both_old_ways(self):
        s = shim("251203004")
        for st in s.t.parsed[0]["stints"]:
            for tl in st.t.values():
                tl["preb"] = tl["oreb"] + tl["dreb"]                # B539: the team's own counted too
        self.assertIn("minutes-weighted mean", " ".join(self.run_gate(s)))
        s = shim("251203004")
        a = s.team_agg()
        for k in ("OREB", "DREB", "OPP_OREB", "OPP_DREB"):
            a["OPP_ALL_" + k[4:] if k.startswith("OPP_") else "ALL_" + k] = a[k]      # B540: the box's men only
        self.assertIn("team ORB%", " ".join(self.run_gate(s)))

    def test_a_check_that_cannot_run_says_so(self):
        self.assertIn("rebound check failed", " ".join(self.run_gate(None)))


if __name__ == "__main__":
    unittest.main()
