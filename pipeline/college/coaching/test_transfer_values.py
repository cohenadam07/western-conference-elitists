"""The men who transferred out carry today's Savant value (Dec 2026), and retention keeps its own count. A made-up season
unless a comment says otherwise; the last test holds the function to a real published season."""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as B  # noqa: E402
import season_value as SV  # noqa: E402


def season(men):
    """[(id, team, rating, recruiting part, possessions)] as a season's table."""
    return dict(players=[[i, f"Man {i}", t] for i, t, *_ in men], values=dict(prtg=dict(r=[m[2] for m in men])), rparts=dict(recruiting=[m[3] for m in men]),
                samples=dict(poss=[m[4] for m in men], poss_g=[m[4] for m in men]))


def bundle(*out):
    return dict(season="2025-26", cts={("1", "coach-a"): dict(values=dict(retention=[41.5, 1]), roster=dict(transfers_out=[dict(o) for o in out]))})


class TransferValues(unittest.TestCase):
    def public(self, doc):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "cbb", "s"))
        with gzip.open(os.path.join(d, "cbb", "s", "2024-25.json.gz"), "wt") as fh:
            json.dump(doc, fh)
        return d

    def test_todays_number_from_the_season_before(self):
        pub = self.public(season([("10", "1", 6.0, 1.0, 1000), ("11", "1", 9.0, 0.0, 1000), ("12", "1", None, 0.0, 40), ("11", "2", -3.0, 0.0, 1000)]))
        b = bundle(dict(eid="10", name="Man 10", to="2", value=148.6), dict(eid="12", name="Man 12", to=None, value=1.0), dict(eid="11", name="Man 11", to="3", value=9.9))
        got = B.transfer_values(b, pub)["cts"][("1", "coach-a")]
        self.assertEqual([(x["eid"], x["savant_value"]) for x in got["roster"]["transfers_out"]], [("11", 90.0), ("10", 50.0), ("12", None)])   # best first, no number last
        self.assertFalse(any("value" in x for x in got["roster"]["transfers_out"]), "the older number is gone, not left beside it")
        self.assertEqual(got["values"]["retention"], [41.5, 1], "retention is not touched")

    def test_the_raw_table_has_it_for_its_own_season(self):
        pub = self.public(season([("10", "1", 6.0, 1.0, 1000), ("10", "2", 3.0, 1.0, 500)]))
        blank = dict.fromkeys(B.MOVE_COLS)
        rows = [[dict(blank, season="2024-25", team=t, player=p, savant_value=99.0, rate=4.4)[c] for c in B.MOVE_COLS] for t, p in (("1", "10"), ("2", "10"), ("1", "77"))]
        b = B.move_values(dict(season="2024-25", data=dict(roster_moves=dict(cols=B.MOVE_COLS, rows=rows))), pub)
        v, rate = B.MOVE_COLS.index("savant_value"), B.MOVE_COLS.index("rate")
        self.assertEqual([(x[v], x[rate]) for x in b["data"]["roster_moves"]["rows"]], [(50.0, 4.4), (10.0, 4.4), (None, 4.4)])   # each team's own, and nothing for a man the page lacks
        self.assertEqual(B.move_values(dict(season="2024-25", data={}), pub)["data"], {})

    def test_running_twice_changes_nothing(self):
        pub = self.public(season([("10", "1", 6.0, 1.0, 1000)]))
        b = B.transfer_values(bundle(dict(eid="10", name="Man 10", to="2", value=5.0)), pub)
        once = json.dumps(list(b["cts"].values()))
        self.assertEqual(json.dumps(list(B.transfer_values(b, pub)["cts"].values())), once)

    def test_a_season_the_site_lacks_has_no_number_rather_than_the_old_one(self):
        b = B.transfer_values(bundle(dict(eid="10", name="Man 10", to="2", value=148.6)), tempfile.mkdtemp())
        self.assertEqual(b["cts"][("1", "coach-a")]["roster"]["transfers_out"], [dict(eid="10", name="Man 10", to="2", savant_value=None)])

    def test_the_refresh_finds_the_tables_from_a_relative_path(self):
        """cloud_run.sh runs `cloud_cbcs.py refresh .`: the folder it builds in must still reach the season tables."""
        import cloud_cbcs as CL
        was = os.getcwd()
        try:
            os.chdir(os.path.join(HERE, "..", "..", ".."))
            tmp = CL.beside(os.path.join(".", "public"))
        finally:
            os.chdir(was)
        self.assertGreater(len(SV.by_player(tmp, "2024-25")), 4000)

    def test_a_list_without_numbers_stops_the_build(self):
        man = dict(eid="10", name="Man 10", to="2", value=148.6)
        with self.assertRaises(SystemExit):
            B.transfer_gate([B.transfer_values(bundle(man), tempfile.mkdtemp())], "nowhere")
        pub = self.public(season([("10", "1", 6.0, 1.0, 1000)]))
        B.transfer_gate([B.transfer_values(bundle(man), pub)], pub)
        early = dict(bundle(man), season="2009-10")
        B.transfer_gate([B.transfer_values(early, tempfile.mkdtemp())], "nowhere")   # the site has no 2008-09
        for s in ("2012-13", "2013-14"):       # their last seasons are on the site since January 2027, so a list without numbers stops it
            with self.assertRaises(SystemExit):
                B.transfer_gate([B.transfer_values(dict(bundle(man), season=s), tempfile.mkdtemp())], "nowhere")

    def test_a_half_rounds_as_the_page_rounds_it(self):
        self.assertEqual([SV._round(x) for x in (2.5, -2.5, 0.5, -0.5, 1.49)], [3, -2, 1, 0, 1])

    def test_a_real_season(self):
        pub = os.path.join(HERE, "..", "..", "..", "public")
        v = SV.by_player(pub, "2024-25")
        self.assertGreater(sum(x is not None for x in v.values()), 4000)
        self.assertEqual([k for k, _ in sorted(v.items(), key=lambda kv: -(kv[1] or 0))[:2]], [("4433569", "2"), ("5041939", "150")], "Johni Broome, then Cooper Flagg, as the page's list has them")

    def test_every_build_does_it(self):
        src = open(os.path.join(HERE, "build.py")).read()
        main = src[src.index("def main():"):]
        self.assertLess(main.index("save_bundle(B)"), main.index("transfer_values(B, a.public)"), "a stored bundle keeps what retention needs")
        self.assertLess(main.index("transfer_values(B, a.public)"), main.index("pass_two(bundles"), "before anything is written")
        self.assertLess(main.index("move_values(B, a.public)"), main.index("pass_two(bundles"), "and the raw table with it")


if __name__ == "__main__":
    unittest.main()
