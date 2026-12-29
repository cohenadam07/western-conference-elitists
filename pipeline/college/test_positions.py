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
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import allsavant as AS  # noqa: E402
import identity as I  # noqa: E402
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
        exact = {"PG": "Guard", "SG": "Guard", "SF": "Wing", "PF": "Forward", "C": "Center"}
        self.assertEqual(P.FIXES, {**P._hand["players"], **P._hand["dropped"]})
        self.assertFalse(set(P._hand["players"]) & set(P._hand["dropped"]), "one reason a player")
        for e, f in P._hand["players"].items():
            self.assertTrue(e.isdigit() and f["label"] in P.POSITIONS and f["name"], f)
            self.assertGreaterEqual(len(f["says"]), 2, "one source is not enough")
            self.assertEqual({exact[x.split("/")[0]] for x in f["says"].values()}, {f["label"]}, f["name"])
        for e, f in P._hand["dropped"].items():
            self.assertTrue(re.fullmatch(r"\d+|x\d+-[a-z]+", e) and f["label"] in P.POSITIONS and f["name"] and f["says"], f)
            for x in f["says"].values():
                said = re.split(r"[/ ,]", x)[0]
                self.assertIn(f["label"], {"G": ("Guard",), "F": ("Wing", "Forward")}.get(said) or (exact[said],), f["name"])
        self.assertEqual(len({f["label"] for f in P._hand["dropped"].values() if f["name"] == "Daniel Akin"}), 1, "one man, one label")

    def rosters(self, rows, drop=None):
        """rows: {season: [(id, name, position, height, weight)]} -> the Mac's roster cache, every finished season's file."""
        os.makedirs(os.path.join(self.dir.name, "ref"), exist_ok=True)
        for s in P.C.SEASONS:
            path = os.path.join(self.dir.name, "ref", f"roster-{int(s[:4]) + 1}.json")
            if s == drop:
                os.remove(path)
                continue
            men = [dict(sourceId=e, name=n, position=p, height=h, weight=w, dateOfBirth="2000-01-01") for e, n, p, h, w in rows.get(s, [])]
            with open(path, "w") as fh:
                json.dump([{"teamSourceId": "38", "players": men}], fh)

    KEPT_ROWS = {"2018-19": [("4278507", "McKinley Wright IV", "Guard", 71, 192), ("4396677", "Jamarius Burton", "Guard", 76, 200), ("77", "Somebody Else", "Center", 84, 260),
                             ("88", "Tall Man", "Forward", 82, 231), ("99", "No Listing", "Athlete", 81, None), ("66", "No Height", "Guard/Forward", None, None)]}
    MEN = {"4278507": "McKinley Wright", "4396677": "Jamarius Burton", "77": "Right Name", "88": "Tall Man", "99": "No Listing", "66": "No Height"}

    def dropped(self, season="2018-19", rates=None):
        """Players with nothing from ESPN, through write(). -> {id: label}, the file's text"""
        with open(os.path.join(self.dir.name, "identity", f"{season}.json"), "w") as fh:
            json.dump({e: {"name": n, "listed": None if e != "88" else "NA", "ht": None, "wt": None} for e, n in self.MEN.items()}, fh)
        for s in P.C.SEASONS:
            if s < season:
                os.makedirs(P.OUT, exist_ok=True)
                with open(os.path.join(P.OUT, f"{s}.json"), "w") as fh:
                    fh.write("{}")
        with mock.patch.object(P, "season_rates", lambda s: rates or {e: [1000, 10.0, 25.0] for e in self.MEN}):
            P.write([season], log=lambda m: None)
        with open(os.path.join(P.OUT, f"{season}.json")) as fh:
            text = fh.read()
        return {e: v[1] for e, v in json.loads(text).items()}, text

    WANT = {"4278507": "Guard", "4396677": "Guard", "77": None, "88": "Forward", "99": "Forward", "66": "Forward"}

    def test_a_player_espn_dropped_is_read_from_the_kept_roster(self):
        self.rosters(self.KEPT_ROWS)
        got, text = self.dropped()
        self.assertEqual(got, self.WANT, "the same rule on his kept row; another man's name under his id is ignored")
        for v in json.loads(text).values():
            self.assertEqual((len(v), len(v[0])), (2, 3), "his own three rates and the label, nothing else")
            self.assertEqual(v[0], [1000, 10.0, 25.0])
        for leak in ("71", "192", "231", "2000-01-01", "McKinley", "Athlete", '"G"', "Guard/"):
            self.assertNotIn(leak, text)
        few = self.dropped(rates={e: [1000, 5.0, 2.0] for e in self.MEN})[0]
        self.assertEqual(few["88"], "Center", "his own career rates decide, as for anyone")

    def test_the_nearest_season_is_read(self):
        self.rosters({"2016-17": [("88", "Tall Man", "Guard", 74, 180)], "2019-20": [("88", "Tall Man", "Center", 84, 250)], "2020-21": [("88", "Tall Man", "Guard", 74, 180)]})
        self.assertEqual(self.dropped()[0]["88"], "Center")

    def test_without_the_mac_the_label_on_file_stands(self):
        self.rosters(self.KEPT_ROWS)
        self.dropped()
        self.rosters(self.KEPT_ROWS, drop="2013-14")
        self.assertIsNone(P.rosters())
        self.assertEqual(self.dropped()[0], self.WANT)

    def test_the_season_in_progress_never_reads_a_kept_row(self):
        self.rosters(self.KEPT_ROWS)
        self.assertEqual(set(self.dropped(P.C.CURRENT)[0].values()), {None})

    def test_the_gate_on_players_espn_dropped(self):
        self.rosters(self.KEPT_ROWS)
        labels = self.dropped()[0]
        few = [1000, 10.0, 25.0]
        fill = [(f"g{i}", "G", 74.0, "Guard") for i in range(60)] + [(f"w{i}", "F", 78.0, "Wing") for i in range(20)] + [(f"f{i}", "F", 81.0, "Forward") for i in range(16)] + [(f"c{i}", "C", 84.0, "Center") for i in range(10)]
        with open(os.path.join(self.dir.name, "identity", "2018-19.json")) as fh:
            ident = json.load(fh)
        ident["77"]["team"] = "38"
        ident.update({e: {"name": e, "listed": x, "ht": h, "wt": 200.0} for e, x, h, _ in fill})
        with open(os.path.join(self.dir.name, "identity", "2018-19.json"), "w") as fh:
            json.dump(ident, fh)
        pub = os.path.join(self.dir.name, "public")
        os.makedirs(os.path.join(pub, "cbb", "s"))
        os.makedirs(os.path.join(pub, "cbb", "teams"))
        with gzip.open(os.path.join(pub, "cbb", "teams", "2018-19.json.gz"), "wt") as fh:
            json.dump({"teams": [{"id": "38", "name": "Colorado"}]}, fh)

        def publish(changed=None, qualified=(), cap=5):
            says = {**labels, **(changed or {})}
            for s in P.C.SEASONS:
                men = [[e, e, h, 200.0, x, 1] for e, _, h, x in fill] + [[e, n, None, None, says[e], int(e != "77" or e in qualified)] for e, n in self.MEN.items()]
                men = men if s == "2018-19" else []
                with gzip.open(os.path.join(pub, "cbb", "s", f"{s}.json.gz"), "wt") as fh:
                    json.dump({"cols": ["id", "name", "ht", "wt", "pos", "qual"], "players": men, "samples": {"poss_g": [few[0]] * len(men)},
                               "values": {k: {"r": [few[i]] * len(men), "rg": [few[i]] * len(men)} for i, k in ((1, "ast_pct"), (2, "tpar"))}}, fh)
            with mock.patch.dict(P.KEPT, {"2018-19": cap}):
                return P.gate(["2018-19"], pub)

        self.assertEqual(publish(), [])
        said = " ".join(publish(qualified=("77",)))
        for words in ("Right Name", "ESPN id 77", "team Colorado", "is qualified and has no position", "position_fixes.json"):
            self.assertIn(words, said)
        self.assertIn("2018-19: 5 labels", " ".join(publish(cap=4)), "one more than was looked at")
        self.assertIn("roster row kept for him", " ".join(publish({"4278507": "Wing"})))
        self.assertIn("no roster row", " ".join(publish({"77": "Guard"}, cap=6)), "a label from nowhere")
        self.rosters(self.KEPT_ROWS, drop="2013-14")
        self.assertEqual(publish(), [], "elsewhere they are counted")
        self.assertEqual(len(publish(cap=4)), 1)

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

    def test_a_height_espn_corrects_reaches_the_label(self):
        """The cloud read each athlete once and kept him: a 7'0" center first read as 5'11" stayed a Guard (Dec 25 2026)."""
        week, asked = I.BIO_DAYS * 86400, []
        espn = {"height": 84, "weight": 265, "displayName": "Big Man"}

        def get(url):
            asked.append(url.rsplit("/", 1)[1])
            if isinstance(espn, Exception):
                raise espn
            return espn

        with tempfile.TemporaryDirectory() as d, mock.patch.object(I, "BIO", d), mock.patch.object(I.E, "get", get):
            def keep(season, age, **rec):
                path = os.path.join(d, season, "7.json")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as fh:
                    json.dump(rec, fh)
                os.utime(path, (time.time() - age, time.time() - age))

            def after(season, age, **rec):
                keep(season, age, **rec)
                asked.clear()
                I.fetch_bio(season, ["7"], log=lambda m: None)
                got = I.load_bio(season, "7")
                return got.get("ht"), got.get("wt"), len(asked)

            now, done = I.CF.CURRENT, "2025-26"
            old = dict(name="Big Man", ht=71, wt=255)
            self.assertEqual(P.label("C", old["ht"], old["wt"]), "Guard")
            ht, wt, n = after(now, week + 60, **old)
            self.assertEqual((ht, wt, n), (84, 265, 1))
            self.assertEqual(P.label("C", ht, wt), "Center")
            self.assertEqual(after(now, week - 3600, **old), (71, 255, 0), "under a week old: not asked for")
            self.assertEqual(after(done, 50 * week, **old), (71, 255, 0), "a finished season is never asked for again")
            espn = {"height": None, "weight": 270, "displayName": "Big Man"}
            self.assertEqual(after(now, week + 60, **dict(old, ht=84)), (84, 270, 1), "a height ESPN blanked keeps its last value")
            espn = None
            self.assertEqual(after(now, week + 60, **old), (71, 255, 1), "a record ESPN no longer has leaves the copy")
            espn = OSError("down")
            self.assertEqual(after(now, week + 60, **old), (71, 255, 1), "a failure leaves the copy")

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
        # on the player card, and under each list that can be cut to a position (the menus are whoMenus()), and under the All-American teams, which are picked by it
        uses = lambda call: {n for n, body in re.findall(r"\nfunction (v[A-Z]\w*)\(.*?\)\{(.*?)(?=\nfunction |\n</script>)", t, re.S) if call in body}  # noqa: E731
        self.assertEqual(uses("+posNote()"), {"vPlayer", "vRatings", "vSeasons", "vAllAmericans", "vLeaders", "vPros"})
        self.assertEqual(uses("whoMenus(d)"), {"vRatings", "vSeasons", "vLeaders", "vPros"}, "a new list with a position menu needs the note too")
        self.assertEqual(t.count("+posNote()"), 6, "once on each")


if __name__ == "__main__":
    unittest.main(verbosity=1)
