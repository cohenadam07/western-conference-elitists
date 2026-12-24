"""
The position rule (positions.py), through the code the nightly run and the full build call: write and gate.

    python3 pipeline/college/test_positions.py       (npm run check:cbb-positions)

CASES are real players as ESPN listed them on December 24, 2026, with the label worked out by hand from the rule in
positions.py's docstring; their rates are the published tables', all minutes. The gate's own copy of the rule is compared
with label() at every height, weight and side of each line, and the page's note is read for the same numbers.
"""
import gzip
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import allsavant as AS  # noqa: E402
import positions as P  # noqa: E402

# name, id, listing, height, weight, {season: [possessions, assist rate, three-point share]}, label
CASES = [("Caleb Holt", "5142722", "G", 77.0, 215.0, {"2026-27": [710, 9.16, 31.4]}, "Guard"),
         ("Amari Allen", "5101833", "G", 78.0, 215.0, {"2025-26": [1683, 17.84, 50.92], "2026-27": [741, 32.13, 48.09]}, "Guard"),
         ("Tim Ibukunoluwa", "5455089", "G", 80.0, 215.0, {"2026-27": [876, 16.15, 20.41]}, "Wing"),
         ("Nasir Meyer", "5313752", "G", 79.0, 202.0, {"2025-26": [1407, 17.17, 47.59], "2026-27": [694, 30.71, 30.17]}, "Guard"),
         ("Coen Carr", "4872740", "F", 78.0, 230.0, {"2023-24": [699, 3.72, 0.0], "2024-25": [1345, 4.95, 8.11], "2025-26": [1718, 7.99, 25.42], "2026-27": [498, 11.97, 20.73]}, "Wing"),
         ("Dame Sarr", "5287474", "F", 80.0, 200.0, {"2025-26": [1480, 7.75, 63.94], "2026-27": [599, 12.89, 54.22]}, "Wing"),
         ("David Punch", "5164368", "F", 79.0, 245.0, {"2024-25": [1093, 5.74, 16.86], "2025-26": [1755, 13.91, 12.99], "2026-27": [630, 11.82, 13.98]}, "Forward"),
         ("Thomas Haugh", "5080489", "F", 81.0, 215.0, {"2023-24": [995, 6.85, 39.17], "2024-25": [1729, 14.23, 43.1], "2025-26": [2054, 10.98, 44.5], "2026-27": [719, 12.71, 45.08]}, "Forward"),
         ("Motiejus Krivas", "5174954", "C", 86.0, 260.0, {"2023-24": [797, 4.01, 0.0], "2024-25": [228, 12.02, 0.0], "2025-26": [1757, 7.22, 5.44], "2026-27": [695, 19.35, 7.09]}, "Center"),
         ("Alijah Arenas", "5144495", "G", 79.0, 199.0, {"2025-26": [674, 16.32, 33.52], "2026-27": [729, 14.87, 31.25]}, "Guard")]
LO, HI = 17.9, 18.1          # either side of the assist line
NO3, YES3 = 19.9, 20.1       # either side of the threes line


class Rule(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.was = (P.OUT, P.CC.HOME)
        P.CC.HOME, P.OUT = self.dir.name, os.path.join(self.dir.name, "positions")
        os.makedirs(os.path.join(self.dir.name, "identity"))

    def tearDown(self):
        P.OUT, P.CC.HOME = self.was
        self.dir.cleanup()

    def season(self, men, season="2026-27", past=None):
        """men: {id: (listed, height, weight, [possessions, assists, threes])} -> what the nightly run writes.
        past: {season: {id: [possessions, assists, threes]}}, the earlier seasons' files as they were written."""
        os.makedirs(P.OUT, exist_ok=True)
        for s in P.C.SEASONS:
            if s < season:
                with open(os.path.join(P.OUT, f"{s}.json"), "w") as fh:
                    json.dump({e: [v, "Guard"] for e, v in ((past or {}).get(s) or {}).items()}, fh)
        with open(os.path.join(self.dir.name, "identity", f"{season}.json"), "w") as fh:
            json.dump({e: {"listed": m[0], "ht": m[1], "wt": m[2]} for e, m in men.items()}, fh)
        with mock.patch.object(P, "season_rates", lambda s: {e: m[3] for e, m in men.items() if m[3]}):
            P.write([season], log=lambda m: None)
        with open(os.path.join(P.OUT, f"{season}.json")) as fh:
            return json.load(fh)

    def test_real_players(self):
        past = {}
        for _, e, _, _, _, seasons, _ in CASES:
            for s, v in seasons.items():
                past.setdefault(s, {})[e] = v
        out = self.season({e: (x, h, w, seasons["2026-27"]) for _, e, x, h, w, seasons, _ in CASES}, past=past)
        self.assertEqual({n: out[e][1] for n, e, *_ in CASES}, {c[0]: c[-1] for c in CASES})
        self.assertEqual(out["5142722"][0], [710, 9.16, 31.4], "next season's run reads his numbers here")

    def test_a_career_counts_every_season_and_the_pull(self):
        """By hand: (1407 x 17.17 + 694 x 30.71 + 300 x 12) / 2401 = 20.44, and 300 possessions of average alone."""
        self.assertAlmostEqual(P.career([(1407, 17.17, 47.59), (694, 30.71, 30.17)])[0], 20.4377, 3)
        self.assertEqual(P.career([]), (12.0, 17.3))
        tall = {"x": ("G", 80.0, 200.0, [100, 0.0, 0.0])}
        self.assertEqual(self.season(tall)["x"][1], "Wing")
        self.assertEqual(self.season(tall, past={"2024-25": {"x": [2000, 25.0, 30.0]}})["x"][1], "Guard", "a season missed between")

    def test_one_hot_week_moves_nobody(self):
        self.assertEqual(self.season({"x": ("G", 80.0, 200.0, [60, 40.0, 0.0])})["x"][1], "Wing")

    def test_a_missing_or_old_season_stops_the_run(self):
        men = {"x": ("G", 74.0, 180.0, [100, 10.0, 30.0])}
        self.season(men)
        for damage in (None, {"x": [0.4, "Guard"]}, {"x": [None, "Big"]}):
            path = os.path.join(P.OUT, "2024-25.json")
            if damage is None:
                os.remove(path)
            else:
                with open(path, "w") as fh:
                    json.dump(damage, fh)
            with self.assertRaises(SystemExit):
                P.before("2026-27")

    def test_both_sides_of_every_line(self):
        for listed, h, w, ast, threes, want in (
                ("G", 78, 200, LO, 0, "Guard"), ("G", 79, 200, LO, 0, "Wing"), ("G", 79, 200, HI, 0, "Guard"), ("G", 84, 200, HI, 0, "Guard"),
                ("F", 76, 200, LO, 0, "Guard"), ("F", 77, 200, LO, 0, "Wing"), ("F", 78, 260, LO, 0, "Wing"), ("F", 79, 229, LO, 0, "Wing"), ("F", 79, 230, LO, 0, "Forward"),
                ("F", 80, 214, LO, 0, "Wing"), ("F", 80, 215, LO, 0, "Forward"), ("F", 81, 200, LO, 0, "Forward"),
                ("F", 82, 230, LO, NO3, "Center"), ("F", 82, 230, LO, YES3, "Forward"), ("F", 83, 230, HI, NO3, "Forward"), ("F", 84, 230, HI, YES3, "Center"),
                ("C", 77, 200, LO, 0, "Guard"), ("C", 78, 200, LO, 0, "Center"), ("C", 79, 250, HI, 0, "Wing"), ("C", 80, 200, HI, YES3, "Center")):
            self.assertEqual(P.label(listed, h, w, ast, threes), want, (listed, h, w, ast, threes))

    def test_the_second_calculation_agrees_everywhere(self):
        for listed in P.SECOND:
            for h in range(66, 92):
                for w in (None, 180, 214, 215, 229, 230, 260):
                    for ast in (LO, HI):
                        for threes in (NO3, YES3):
                            self.assertEqual(P.second(listed, h, w, ast, threes), {P.label(listed, h, w, ast, threes)}, (listed, h, w, ast, threes))
        self.assertEqual(P.second("G", 80, 200, 18.0, 0), {"Guard", "Wing"}, "rounded onto the line, either is right")

    def test_the_finer_listings(self):
        for listed, h, want in (("PG", 74, "Guard"), ("SG", 79, "Wing"), ("SF", 78, "Wing"), ("PF", 81, "Forward"), ("G-F", 77, "Wing"), ("F-C", 83, "Center"), ("F/C", 81, "Forward")):
            self.assertEqual(P.label(listed, h), want, listed)

    def test_the_hand_list(self):
        for e, f in P.FIXES.items():
            self.assertTrue(e.isdigit() and f["label"] in P.POSITIONS and f["name"], f)
            first = {{"PG": "Guard", "SG": "Guard", "SF": "Wing", "PF": "Forward", "C": "Center"}[x.split("/")[0]] for x in f["says"].values()}
            self.assertGreaterEqual(len(f["says"]), 2, "one source is not enough")
            self.assertEqual(first, {f["label"]}, f["name"])

    def test_what_is_missing_is_never_read_as_tall(self):
        nan = float("nan")
        for h in (None, nan, 0, ""):
            self.assertEqual([P.label(x, h) for x in ("G", "F", "C", None, "NA")], ["Guard", "Forward", "Center", None, None], h)
        for listed in (None, "NA", "ATH", ""):
            self.assertEqual([P.label(listed, h) for h in (74, 78, 80, 83)], ["Guard", "Wing", "Forward", "Center"], listed)
        for w in (None, nan, 0, ""):
            self.assertEqual([P.label("F", h, w) for h in (79, 80)], ["Wing", "Forward"], w)

    def test_old_and_new_labels_never_mix(self):
        P.check_labels("2026-27", ["Guard", "Center", None])
        with self.assertRaises(SystemExit):
            P.check_labels("2025-26", ["Guard", "Wing", "Big"])

    def test_the_gate_stops_a_publish(self):
        few = [500, 10.0, 10.0]
        men = {f"g{i}": ("G", 74.0, 180.0, few) for i in range(10)} | {f"w{i}": ("F", 78.0, 210.0, few) for i in range(4)} | {f"f{i}": ("F", 81.0, 225.0, few) for i in range(4)} | {f"c{i}": ("C", 83.0, 240.0, few) for i in range(3)}
        men["big"] = ("G", 80.0, 200.0, [100, 0.0, 0.0])          # a Guard by last season's passing only
        labels = {e: v[1] for e, v in self.season(men, past={"2025-26": {"big": [2000, 25.0, 30.0]}}).items()}
        self.assertEqual(labels["big"], "Guard")
        pub = os.path.join(self.dir.name, "public")
        os.makedirs(os.path.join(pub, "cbb", "s"))

        def table(season, rows):
            """rows: [id, name, height, weight, label, [possessions, assists, threes]]"""
            col = lambda k: [r[5][k] for r in rows]  # noqa: E731
            with gzip.open(os.path.join(pub, "cbb", "s", f"{season}.json.gz"), "wt") as fh:
                json.dump({"cols": ["id", "name", "ht", "wt", "pos"], "players": [r[:5] for r in rows], "samples": {"poss_g": col(0)},
                           "values": {"ast_pct": {"r": col(1), "rg": col(1)}, "tpar": {"r": col(2), "rg": col(2)}}}, fh)

        for s in P.C.SEASONS:
            table(s, [["big", "BIG", 80.0, 200.0, "Guard", [2000, 25.0, 30.0]]] if s == "2025-26" else [])

        def publish(changed=None, drop=0):
            rows = [[e, e.upper(), m[1], m[2], {**labels, **(changed or {})}[e], m[3]] for e, m in men.items()]
            rows += [[f"x{i}", "X", 75.0, 180.0, "Guard", few] for i in range(drop)]
            table("2026-27", rows)
            return P.gate(["2026-27"], pub)

        self.assertEqual(publish(), [])
        self.assertEqual(len(publish({"g0": "Wing"})), 1)
        self.assertEqual(len(publish({"big": "Wing"})), 1, "a label that forgot his earlier seasons")
        self.assertEqual(len(publish({"c0": "Big"})), 1, "an old label")
        self.assertEqual(len(publish({"f0": None})), 1, "a player with a listing and no label")
        self.assertEqual(len(publish(drop=3)), 1, "a listing file that is missing players is not a pass")
        self.assertTrue(any("Wings are" in x for x in publish({f"w{i}": "Guard" for i in range(4)})), "a group far off its usual size")
        with mock.patch.dict(P.FIXES, {"g1": {"name": "G1", "label": "Wing"}}):
            self.assertEqual(len(publish()), 1, "a hand correction that was not applied")
            self.assertEqual(publish({"g1": "Wing"}), [])
        with mock.patch.dict(P.FIXES, {"g1": {"name": "Somebody Else", "label": "Guard"}}):
            self.assertEqual(len(publish()), 1, "a hand correction under another man's id")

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
        for words in (f"a listed guard {feet(P.GUARD_MAX_HT)} or shorter", f"assists on {P.RUNS_OFFENSE:.0f}% or more", f"a listed forward from {feet(P.SHORT_F_MAX_HT + 1)} to {feet(P.WING_MAX_HT)}",
                      f"A {feet(P.WING_MAX_HT + 1)} forward under {P.LIGHT_LB} pounds", f"a listed forward {feet(P.WING_MAX_HT + 1)} or {feet(P.FORWARD_MAX_HT)}",
                      f"a {feet(P.WING_MAX_HT)} one of {P.HEAVY_LB} pounds or more", f"a {feet(P.FORWARD_MAX_HT + 1)} or {feet(P.STRETCH_MAX_HT)} one who shoots threes ({P.SHOOTS_THREES:.0f}% or more",
                      f"any other listed forward {feet(P.FORWARD_MAX_HT + 1)} or taller"):
            self.assertIn(words, note)
        self.assertEqual(t.count("+posNote()"), 2, "on the player card and under the All-Savant Teams")


if __name__ == "__main__":
    unittest.main(verbosity=1)
