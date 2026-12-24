"""
The position rule (positions.py), through the code the nightly run and the full build call: write and gate.

    python3 pipeline/college/test_positions.py       (npm run check:cbb-positions)

CASES are real players as ESPN listed them on December 24, 2026, with the label worked out by hand from the rule in
positions.py's docstring. The gate's own copy of the rule is compared with label() at every height, and the page's note
is read for the same heights.
"""
import gzip
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import allsavant as AS  # noqa: E402
import positions as P  # noqa: E402

CASES = [("Caleb Holt", "G", 77.0, "Guard"), ("Tounde Yessoufou", "G", 77.0, "Guard"), ("Amari Allen", "G", 78.0, "Wing"),
         ("Tim Ibukunoluwa", "G", 80.0, "Wing"), ("Cameron Boozer", "F", 80.0, "Forward"), ("Yaxel Lendeborg", "F", 81.0, "Forward"),
         ("Motiejus Krivas", "C", 86.0, "Center")]


class Rule(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.was = (P.OUT, P.CC.HOME)
        P.CC.HOME, P.OUT = self.dir.name, os.path.join(self.dir.name, "positions")
        os.makedirs(os.path.join(self.dir.name, "identity"))

    def tearDown(self):
        P.OUT, P.CC.HOME = self.was
        self.dir.cleanup()

    def season(self, men, season="2026-27"):
        """men: {id: (listed, height)} -> what the nightly run writes."""
        with open(os.path.join(self.dir.name, "identity", f"{season}.json"), "w") as fh:
            json.dump({e: {"listed": x, "ht": h} for e, (x, h) in men.items()}, fh)
        P.write([season], log=lambda m: None)
        with open(os.path.join(P.OUT, f"{season}.json")) as fh:
            return json.load(fh)

    def test_real_players(self):
        out = self.season({n: (x, h) for n, x, h, _ in CASES})
        self.assertEqual({n: v[1] for n, v in out.items()}, {n: want for n, _, _, want in CASES})

    def test_both_sides_of_every_line(self):
        for listed, h, want in (("G", 77, "Guard"), ("G", 78, "Wing"), ("G", 84, "Wing"), ("F", 75, "Wing"), ("F", 79, "Wing"), ("F", 80, "Forward"),
                                ("F", 81, "Forward"), ("F", 82, "Center"), ("C", 71, "Center"), ("C", 90, "Center")):
            self.assertEqual(P.label(listed, h), want, (listed, h))

    def test_the_second_calculation_agrees_at_every_height(self):
        for listed, rule in P.SECOND.items():
            for half in range(2 * 66, 2 * 92):
                if half % 2 == 0:
                    self.assertEqual(rule(half / 2), P.label(listed, half / 2), (listed, half / 2))

    def test_the_finer_listings(self):
        for listed, h, want in (("PG", 74, "Guard"), ("SG", 78, "Wing"), ("SF", 78, "Wing"), ("PF", 81, "Forward"), ("G-F", 77, "Wing"), ("F-C", 83, "Center"), ("F/C", 81, "Forward")):
            self.assertEqual(P.label(listed, h), want, listed)

    def test_what_is_missing_is_never_read_as_tall(self):
        nan = float("nan")
        for h in (None, nan, 0, ""):
            self.assertEqual([P.label(x, h) for x in ("G", "F", "C", None, "NA")], ["Guard", "Forward", "Center", None, None], h)
        for listed in (None, "NA", "ATH", ""):
            self.assertEqual([P.label(listed, h) for h in (74, 78, 80, 83)], ["Guard", "Wing", "Forward", "Center"], listed)

    def test_no_stat_and_no_other_season_can_move_him(self):
        """Last season's label is not read, unlike the old blend's carry-over."""
        os.makedirs(P.OUT)
        with open(os.path.join(P.OUT, "2025-26.json"), "w") as fh:
            json.dump({"holt": [-0.05, "Wing"]}, fh)
        self.assertEqual(self.season({"holt": ("G", 77.0)})["holt"], [None, "Guard"])

    def test_old_and_new_labels_never_mix(self):
        P.check_labels("2026-27", ["Guard", "Center", None])
        with self.assertRaises(SystemExit):
            P.check_labels("2025-26", ["Guard", "Wing", "Big"])

    def test_the_gate_stops_a_publish(self):
        men = {f"g{i}": ("G", 74.0) for i in range(9)} | {f"w{i}": ("F", 78.0) for i in range(5)} | {f"f{i}": ("F", 80.0) for i in range(3)} | {f"c{i}": ("C", 83.0) for i in range(3)}
        labels = {e: v[1] for e, v in self.season(men).items()}
        pub = os.path.join(self.dir.name, "public")
        os.makedirs(os.path.join(pub, "cbb", "s"))

        def publish(changed=None, drop=0):
            rows = [[e, e.upper(), men[e][1], {**labels, **(changed or {})}[e]] for e in men]
            rows += [[f"x{i}", "X", 75.0, "Guard"] for i in range(drop)]
            with gzip.open(os.path.join(pub, "cbb", "s", "2026-27.json.gz"), "wt") as fh:
                json.dump({"cols": ["id", "name", "ht", "pos"], "players": rows}, fh)
            return P.gate(["2026-27"], pub)

        self.assertEqual(publish(), [])
        self.assertEqual(len(publish({"g0": "Wing"})), 1)
        self.assertEqual(len(publish({"c0": "Big"})), 1, "an old label")
        self.assertEqual(len(publish({"f0": None})), 1, "a player with a listing and no label")
        self.assertEqual(len(publish(drop=3)), 1, "a listing file that is missing players is not a pass")
        self.assertTrue(any("Wings are" in x for x in publish({f"w{i}": "Guard" for i in range(5)})), "a group far off its usual size")

    def test_all_savant_seats(self):
        """Two guards, the best two of wings and forwards together, a center."""
        men = [("g1", "Guard", 9), ("g2", "Guard", 8), ("f1", "Forward", 7), ("f2", "Forward", 6), ("w1", "Wing", 5), ("c1", "Center", 1), ("g3", "Guard", 7.5)]
        rows = [[i, i, "1", pos, "Sr", None, None, None, None, None, None, True, 2, True] for i, pos, _ in men]
        doc = dict(season="2025-26", through="2026-04-06", players=rows, values={"value": {"r": [v for *_, v in men]}})
        first = AS.teams(doc, True)["national"]["1"]
        self.assertEqual([(x["id"], x["slot"]) for x in first], [("g1", "Guard"), ("g2", "Guard"), ("f1", "Forward"), ("f2", "Forward"), ("c1", "Center")])

    def test_the_page_says_what_the_code_does(self):
        with open(os.path.join(HERE, "..", "..", "public", "college-basketball-savant.html"), encoding="utf-8") as fh:
            t = fh.read()
        note = re.search(r"function posNote\(\)\{.*?\n", t).group(0)
        feet = lambda n: f"{n // 12}′{n % 12}″"  # noqa: E731
        for words in (f"a listed guard, {feet(P.GUARD_MAX_HT)} or shorter", f"a listed forward {feet(P.WING_MAX_HT)} or shorter",
                      f"a listed forward, {feet(P.WING_MAX_HT + 1)} or {feet(P.FORWARD_MAX_HT)}", f"a listed forward {feet(P.FORWARD_MAX_HT + 1)} or taller"):
            self.assertIn(words, note)
        self.assertEqual(t.count("+posNote()"), 2, "on the player card and under the All-Savant Teams")


if __name__ == "__main__":
    unittest.main(verbosity=1)
