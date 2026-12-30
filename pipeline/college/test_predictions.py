"""test_predictions.py: the predictions page's ledger. A prediction is locked an hour before tip and never touched again,
a changed game is void, and the scoreboard's arithmetic is right.

    python3 test_predictions.py        a few seconds, committed files only, nothing written
"""
import copy
import datetime as dt
import json
import os
import subprocess
import tempfile
import unittest

import pandas as pd

import predictions as P

NOW = dt.datetime(2026, 12, 24, 12, 0, tzinfo=dt.timezone.utc)
M = P.Model("2026-27", NOW.date())
A, B, C = "356", "150", "2305"      # Illinois, Duke, Kansas


def ev(gid, start, h=A, a=B, status="STATUS_SCHEDULED", neutral=False, valid=True):
    return dict(gid=gid, start=start, valid=valid, neutral=neutral, home=h, away=a, tv=["ESPN"], venue="Hall", city="Town", status=status)


def at(hours):
    return P.stamp(NOW + dt.timedelta(hours=hours))


class Lock(unittest.TestCase):
    def one(self, old, sched, now=NOW):
        new, up, other = P.lock(old, sched, M, now)
        P.check(old, new, up, sched, M, now)
        return new, up, other

    def test_an_hour_before_tip(self):
        new, _, _ = self.one({}, [ev("1", at(1.1)), ev("2", at(1.0)), ev("3", at(-1))])
        self.assertEqual(list(new["games"]), ["1"])

    def test_a_locked_row_never_changes(self):
        first, _, _ = self.one({}, [ev("1", at(3))])
        row = [*first["games"]["1"][:4], 1.0, 70.5, 69.5, 53.5, *first["games"]["1"][8:]]       # as if the model said so then
        old = dict(first, games={"1": row})
        early, _, _ = self.one(old, [ev("1", at(3))], NOW + dt.timedelta(hours=1))
        self.assertNotEqual(early["games"]["1"], row, "still open: predicted again")
        late, up, _ = self.one(old, [ev("1", at(3))], NOW + dt.timedelta(hours=2, minutes=1))
        self.assertEqual(late["games"]["1"], row)
        self.assertEqual(up[0]["m"], 1.0, "the page shows the locked number, not today's")

    def test_postponed_then_played(self):
        first, _, _ = self.one({}, [ev("1", at(3))])
        off, up, _ = self.one(first, [ev("1", at(3), status="STATUS_POSTPONED")], NOW + dt.timedelta(hours=4))
        self.assertEqual((off["games"], up), (first["games"], []))
        again, _, _ = self.one(off, [ev("1", at(72))], NOW + dt.timedelta(hours=48))
        self.assertEqual(again["games"]["1"][0], at(72))

    def test_tip_moved_ahead_of_the_lock_is_void(self):
        first, _, _ = self.one({}, [ev("1", at(30))])
        moved, _, _ = self.one(first, [ev("1", at(-1), status="STATUS_FINAL")], NOW + dt.timedelta(hours=1))
        self.assertEqual(moved["void"], {"1": "tip moved ahead of the lock"})

    def test_not_d1_and_no_set_time(self):
        new, _, other = self.one({}, [ev("1", at(5), a="999999"), ev("2", at(5), valid=False)])
        self.assertEqual((new["games"], other), ({}, 1))


class Gate(unittest.TestCase):
    def setUp(self):
        self.s = [ev("1", at(5))]
        self.new, self.up, _ = P.lock({}, self.s, M, NOW)

    def refused(self, why, old=None, new=None, now=NOW, sched=None):
        with self.assertRaisesRegex(SystemExit, why):
            P.check(old or {}, new or self.new, self.up, self.s if sched is None else sched, M, now)

    def test_a_rewritten_or_dropped_row(self):
        later = NOW + dt.timedelta(hours=9)
        for games in ({}, {"1": [*self.new["games"]["1"][:4], 9.9, *self.new["games"]["1"][5:]]}):
            self.refused("changed", old=self.new, new=dict(self.new, games=games), now=later)

    def test_a_row_made_after_the_lock(self):
        n = copy.deepcopy(self.new)
        n["games"]["1"][-1] = at(4.5)
        self.refused("too close", new=n)

    def test_a_score_that_does_not_add_up(self):
        n = copy.deepcopy(self.new)
        n["games"]["1"][5] += 3
        self.refused("add up", new=n)

    def test_home_court_on_a_neutral_floor(self):
        n = copy.deepcopy(self.new)
        n["games"]["1"][3] = 1
        self.refused("neutral floor", new=n)

    def test_two_solvers_apart(self):
        was, P.SOLVERS_APART = P.SOLVERS_APART, {"11": -1, "later": -1}
        try:
            self.refused("solvers")
        finally:
            P.SOLVERS_APART = was

    def test_a_failed_check_writes_nothing(self):
        was_out, was = P.OUT, P.SOLVERS_APART
        with tempfile.TemporaryDirectory() as d:
            P.OUT, P.SOLVERS_APART = d, {"11": -1, "later": -1}
            try:
                with self.assertRaises(SystemExit):
                    P.refresh("2026-27", self.s, NOW)
                self.assertEqual(os.listdir(d), [])
                P.SOLVERS_APART = was
                P.refresh("2026-27", self.s, NOW)
                self.assertEqual(sorted(os.listdir(d)), ["accuracy.json.gz", "locked-2026-27.json.gz", "now.json.gz"])
                doc = P.load("now.json.gz")
                self.assertEqual((len(doc["up"]), doc["score"]["n"], doc["score"]["locked"]), (1, 0, 1))
                json.dumps(doc, allow_nan=False)
            finally:
                P.OUT, P.SOLVERS_APART = was_out, was


class Said(unittest.TestCase):
    """The page's path to a prediction, against the replay's: the same morning, the same games, the same numbers."""

    def test_a_past_morning(self):
        day = "2026-12-19"
        want = P.F.replay("2026-27", start=day, stop=day)
        b = M.L["building"]
        want["building"] = want.home * want.h.map(b).fillna(0.0)
        want["pred"], want["sd"], want["win"] = P.F.apply(want, M.L)
        gm, lg = P.F.games("2026-27"), P.F.logs("2026-27")
        m = object.__new__(P.Model)
        m.season, m.L, m.T = "2026-27", M.L, M.T
        m.S = P.F.Season("2026-27", gm[gm.date < day].reset_index(drop=True), lg[lg.date < day].reset_index(drop=True))
        prior = m.S.prior("9999")
        m.fits = [P.F.rate(m.S.clean, day, prior, s) for s in (None, P.F.ridge)]
        m.r = m.fits[0][0]
        got = m.predict([ev(x.gid, day + "T23:00Z", x.h, x.a, neutral=x.home == 0) for x in want.itertuples()])
        self.assertGreater(len(want), 60)
        for x in want.itertuples():
            g = got[x.gid]
            self.assertLess(abs(g["m"] - x.pred), .051)
            self.assertLess(abs(g["w"] - 100 * x.win), .051)
            self.assertLess(abs(g["hp"] - g["ap"] - g["m"]), .051)

    def test_home_court_is_all_of_it(self):
        """Duke at Illinois, then on a neutral floor: the two margins differ by the home court the page shows, and no more.
        (The first draft left the rating's own 2.2% inside team strength and showed Michigan a minus.)"""
        g = [ev("1", "2026-12-26T20:00Z"), ev("2", "2026-12-26T20:00Z", neutral=True)]
        at, off = (M.predict([x])[x["gid"]] for x in g)
        self.assertEqual(off["hc"], 0.0)
        self.assertAlmostEqual(at["m"] - off["m"], at["hc"], delta=.11)
        self.assertGreater(at["hc"], 1.0)

    def test_rest_counts_a_game_not_played_yet(self):
        """Duke at Illinois on the 26th: with a game booked for the 25th, Duke is on its second game in two days."""
        g = ev("1", "2026-12-26T20:00Z")
        alone = M.predict([g])["1"]
        after = M.predict([g, ev("2", "2026-12-25T20:00Z", C, B)])["1"]
        self.assertEqual(alone["rest"], 0.0)
        self.assertAlmostEqual(after["rest"], -M.L["w"]["back_to_back"], delta=.051)
        self.assertAlmostEqual(after["m"] - alone["m"], after["rest"], delta=.11)


class Score(unittest.TestCase):
    """By hand. Game 1: we said home by 5, line home by 3, final home by 9: misses 4 and 6. Game 2: we said away by 2,
    line home by 1, final away by 4: misses 2 and 5. Typical miss: ours sqrt((16+4)/2) = 3.16, the line's
    sqrt((36+25)/2) = 5.52. We had both winners, the line one. Game 3 has no line, so it is in neither average."""
    X = pd.DataFrame([("1", "2026-11-03", 5., 9, -3., A, B, 0, 80, 71, .67), ("2", "2026-11-09", -2., -4, -1., A, C, 0, 60, 64, .43), ("3", "2026-11-09", 1., 30, None, C, B, 0, 90, 60, .53)],
                     columns=["gid", "date", "pred", "actual", "spread", "h", "a", "n", "hp", "ap", "win"])

    def test_by_hand(self):
        s = P.stats(self.X)
        self.assertEqual((s["n"], s["no_line"], s["us"], s["line"], s["closer"], s["win"], s["lwin"], s["few"]), (2, 1, 3.16, 5.52, 2, 100.0, 50.0, True))
        self.assertEqual([(w["d"], w["n"], w["us"]) for w in s["weeks"]], [("2026-11-01", 1, 4.0), ("2026-11-08", 1, 2.0)])

    def test_real_finals(self):
        """Three finals of this season graded from the ledger's shape; one with the site changed is void."""
        g = M.gm.head(3)
        made = "2026-10-31T12:00Z"
        led = dict(games={x.gid: [x.date + "T23:00Z", x.home, x.away, int(x.neutral), 1.0, 71.0, 70.0, 53.5, 11.0, 0.0, 0.0, 0.0, made] for x in g.itertuples()}, void={})
        led["games"][g.gid.iloc[2]][3] ^= 1
        d = P.graded(led, M.gm)
        self.assertEqual(list(d.actual), [int(x) for x in (g.hp - g.ap).head(2)])
        self.assertEqual(list(led["void"].values()), ["teams or site changed"])
        self.assertEqual(P.missed(led, M.gm), int((M.gm.date >= g.date.min()).sum()) - 3)

    def test_calibration_uses_the_locked_chance(self):
        self.assertEqual([(c["lo"], c["n"], c["said"]) for c in P.stats(self.X)["cal"]], [(50, 1, 57.0), (60, 1, 67.0)])

    def test_the_replay_is_the_forecast_test(self):
        """The replay on the page, against the published games file: the line's miss, worked out again."""
        s = P.load("replay-2026-27.json.gz")["score"]
        q = M.gm[M.gm.spread.notna() & (M.gm.date <= s["last"])]
        self.assertEqual(s["n"], len(q))
        self.assertAlmostEqual(s["line"], (((q.spread + q.hp - q.ap) ** 2).mean()) ** .5, delta=.02)


class Accuracy(unittest.TestCase):
    """The files behind the accuracy charts, against the games files and the box scores, read another way."""

    def test_the_locked_games_reach_the_charts(self):
        """A morning's refresh with twelve locked finals: the charts' file holds them, and the list says so."""
        g = M.gm.head(12)
        row = lambda x: [x.date + "T23:00Z", x.home, x.away, int(x.neutral), 1.0, 71.0, 70.0, 53.5, 11.0, 0.0, 0.0, 0.0, "2026-10-31T12:00Z"]  # noqa: E731
        was = P.OUT
        with tempfile.TemporaryDirectory() as d:
            P.OUT = d
            try:
                P.save("locked-2026-27.json.gz", dict(season="2026-27", cols=P.COLS, games={x.gid: row(x) for x in g.itertuples()}, void={}))
                P.refresh("2026-27", [ev("1", at(5))], NOW)
                f, (t,) = P.load("games-locked-2026-27.json.gz"), P.load("accuracy.json.gz")["files"]
            finally:
                P.OUT = was
        self.assertEqual((t["kind"], t["n"], len(f["m"])), ("locked", 12, 12))
        self.assertEqual(t["won"], int((g.hp > g.ap).sum()))
        self.assertAlmostEqual(t["miss"], ((1 - (g.hp - g.ap)) ** 2).mean() ** .5, delta=.006)

    def test_a_bad_file_is_refused(self):
        d = P.load("games-replay-2026-27.json.gz")
        for k, v in (("w", 1010), ("m", 900), ("h3", 95), ("hp", d["ap"][0])):
            b = copy.deepcopy(d)
            b[k][0] = v
            with self.assertRaises(SystemExit, msg=k):
                P.totals(b)

    def test_scores_lines_and_threes_are_the_sources(self):
        for s in ("2025-26", "2026-27"):
            d, g = P.load(f"games-replay-{s}.json.gz"), P.F.rd("cbb", "games", s)
            c = {k: i for i, k in enumerate(g["cols"])}
            src = {(r[c["date"]], str(r[c["home"]]), str(r[c["away"]])): r for r in g["rows"]}
            made = {}
            for t in ("356", "150", "2305"):          # Illinois, Duke, Kansas: straight from their own files
                with P.gzip.open(os.path.join(P.HERE, "..", "..", "public", "cbb", "t", s, f"{t}.json.gz")) as h:
                    log = json.load(h)["log"]
                for games in log.values():
                    for x in games:
                        z = dict(zip(P.F.LOG, x))
                        if z["min"]:
                            q = made.setdefault((t, z["md"], z["team_pts"]), [0, 0])
                            q[0] += z["fg3m"]
                            q[1] += z["fg3a"]
            seen = 0
            for i in range(len(d["m"])):
                day, h, a = d["days"][d["d"][i]], d["teams"][d["h"][i]][0], d["teams"][d["a"][i]][0]
                r = src[day, h, a]
                self.assertEqual((d["hp"][i], d["ap"][i]), (r[c["home_pts"]], r[c["away_pts"]]))
                self.assertEqual(d["l"][i], None if r[c["home_spread"]] is None else round(-10 * r[c["home_spread"]]))
                for t, k, pts in ((h, "h3", d["hp"][i]), (a, "a3", d["ap"][i])):
                    if t in ("356", "150", "2305"):
                        self.assertEqual([d[k][i], d[k + "a"][i]], made[t, day[5:], pts])
                        seen += 1
            self.assertGreater(seen, 25)


class Corrected(unittest.TestCase):
    """A result ESPN corrects after it was graded (B622: Southern at Oregon, 100-85 one night and 100-84 two weeks on)."""

    def setUp(self):
        self.was, self.dir = P.OUT, tempfile.TemporaryDirectory()
        self.files = {f: P.load(f) for f in ("games-replay-2026-27.json.gz", "replay-2026-27.json.gz", "accuracy.json.gz")}
        P.OUT = self.dir.name

    def tearDown(self):
        P.OUT = self.was
        self.dir.cleanup()

    def saved(self, **change):
        """The files as they stood before a correction: {column: {row: value}}."""
        f = copy.deepcopy(self.files)
        d = f["games-replay-2026-27.json.gz"]
        for k, v in change.items():
            for i, y in v.items():
                d[k][i] = y
        for name, doc in f.items():
            P.save(name, doc)
        return d

    def oregon(self):
        d = self.files["games-replay-2026-27.json.gz"]
        t = [x[0] for x in d["teams"]]
        return next(i for i in range(len(d["m"])) if d["days"][d["d"][i]] == "2026-12-16" and t[d["h"][i]] == "2483")

    def test_nothing_to_correct_writes_nothing(self):
        for name, doc in self.files.items():
            P.save(name, doc)
        for name in self.files:
            os.utime(os.path.join(P.OUT, name), (1, 1))
        self.assertEqual(P.corrected("2026-27"), [])
        self.assertEqual({os.path.getmtime(os.path.join(P.OUT, name)) for name in self.files}, {1})

    def test_a_corrected_score_is_scored_again(self):
        i = self.oregon()
        right = self.files["games-replay-2026-27.json.gz"]["ap"][i]
        old = self.saved(ap={i: right + 1})
        (c,) = P.corrected("2026-27")
        self.assertEqual((c["date"], c["was"]["ap"], c["now"]["ap"]), ("2026-12-16", right + 1, right))
        d = P.load("games-replay-2026-27.json.gz")
        self.assertEqual(d["ap"][i], right)
        self.assertEqual([k for k in d if d[k] != old[k] and k != "old"], ["ap"], "the prediction and every other game stay")
        miss = round((sum((m / 10 - h + a) ** 2 for m, h, a in zip(d["m"], d["hp"], d["ap"])) / len(d["m"])) ** .5, 2)
        self.assertEqual(next(t for t in P.load("accuracy.json.gz")["files"] if t["f"] == "games-replay-2026-27")["miss"], miss)
        lined = [(m, h, a) for m, h, a, l in zip(d["m"], d["hp"], d["ap"], d["l"]) if l is not None]
        s = P.load("replay-2026-27.json.gz")["score"]
        self.assertEqual((s["n"], s["us"]), (len(lined), round((sum((m / 10 - h + a) ** 2 for m, h, a in lined) / len(lined)) ** .5, 2)))
        self.assertAlmostEqual(d["old"][0], self.files["games-replay-2026-27.json.gz"]["old"][0], delta=.5)
        self.assertEqual(P.corrected("2026-27"), [], "once is enough")

    def test_corrected_threes_leave_the_misses_alone(self):
        i = self.oregon()
        n = self.files["games-replay-2026-27.json.gz"]["a3a"][i]
        self.saved(a3a={i: n + 1})
        self.assertEqual(len(P.corrected("2026-27")), 1)
        for f in ("games-replay-2026-27.json.gz", "replay-2026-27.json.gz"):
            self.assertTrue(P.load(f) == self.files[f], f)

    def test_another_floor_is_not_a_correction(self):
        i = self.oregon()
        d = self.saved(n={i: 1})
        with self.assertRaises(SystemExit):
            P.corrected("2026-27")
        self.assertEqual(P.load("games-replay-2026-27.json.gz"), d)

    def test_a_locked_game_is_graded_on_the_score_of_the_day(self):
        g = M.gm.iloc[0]
        led = dict(games={g.gid: [g.date + "T23:00Z", g.home, g.away, int(g.neutral), 1.0, 71.0, 70.0, 53.5, 11.0, 0.0, 0.0, 0.0, "2026-10-31T12:00Z"]}, void={})
        fixed = M.gm.assign(ap=M.gm.ap.where(M.gm.gid != g.gid, g.ap - 1))
        a, b = P.graded(led, M.gm).iloc[0], P.graded(led, fixed).iloc[0]
        self.assertEqual((b.ap, b.actual, b.pred), (a.ap - 1, a.actual + 1, a.pred))

    def nightly(self, fails=""):
        """cloud_run.sh's own predictions step, with each command written down instead of run."""
        sh = open(os.path.join(P.HERE, "cloud_run.sh")).read()
        step = sh[sh.index("\npredictions() {"):]
        step = step[:step.index("\n}\n") + 3]
        stub = f'''CC=x; MODE=once; dr_branch_run() {{ return 1; }}
python3() {{ echo "ran $4" >&3; echo "$4 said"; [ "$4" != "{fails}" ]; }}
git() {{ :; }}
bash() {{ echo "light $3: $4" >&3; }}'''
        return subprocess.run(["bash", "-c", f"exec 3>&1 >/dev/null\n{stub}\n{step}\npredictions"], capture_output=True, text=True, check=True).stdout.splitlines()

    def test_the_nightly_step(self):
        ran = ["ran corrected", "ran refresh", "ran rivals"]
        self.assertEqual(self.nightly(), ran + ["light success: refresh said"])
        *same, light = self.nightly("corrected")
        self.assertEqual(same, ran, "tonight's games are still locked when a correction fails")
        self.assertTrue(light.startswith("light failure:") and "a corrected past result is not" in light, light)


class Rivals(unittest.TestCase):
    """Other sites' scores beside ours: the same games for all, nothing changed after tip, nobody's sides swapped."""

    def file(self, n=3):
        # home wins by 9, by 1, loses by 6, over and over. We say 5, 2, 1; the line 3, 1, -1
        return dict(season="2026-27", kind="locked", teams=[["1", "Aa", "A"], ["2", "Bb", "B"]], days=[f"d{i:03d}" for i in range(n)], d=list(range(n)), h=[0] * n, a=[1] * n,
                    m=[[50, 20, 10][i % 3] for i in range(n)], l=[[30, 10, -10][i % 3] for i in range(n)], hp=[[80, 60, 70][i % 3] for i in range(n)], ap=[[71, 59, 76][i % 3] for i in range(n)])

    def run_(self, n=3, espn=(6, 0, -2), drop=(), late=()):
        gids = {(f"d{i:03d}", "1", "2"): str(i) for i in range(n)}
        say = {str(i): dict(home_mov=float(espn[i % 3]), at="2026-12-28T21:00Z" if i in late else "2026-12-28T09:00Z") for i in range(n) if i not in drop}
        return P.beside(self.file(n), gids, say, {str(i): "2026-12-28T20:00Z" for i in range(n)})

    def test_by_hand(self):
        r = self.run_()
        self.assertEqual((r["n"], r["of"], r["late"], r["first"], r["last"]), (3, 3, 0, "d000", "d002"))
        self.assertEqual((r["us"], r["espn"], r["line"]), (round((66 / 3) ** .5, 2), round((26 / 3) ** .5, 2), round((61 / 3) ** .5, 2)))

    def test_all_sides_lose_a_game_one_lacks(self):
        late, gone = self.run_(late=(2,)), self.run_(drop=(2,))
        self.assertEqual((late["n"], late["late"], gone["n"], gone["late"]), (2, 1, 2, 0))
        for r in (late, gone):
            self.assertEqual((r["us"], r["espn"], r["line"]), (round((17 / 2) ** .5, 2), round((10 / 2) ** .5, 2), round((36 / 2) ** .5, 2)))

    def test_a_projection_without_a_time_is_not_used(self):
        r = P.beside(self.file(1), {("d000", "1", "2"): "0"}, {"0": dict(home_mov=4.0)}, {"0": "2026-12-28T20:00Z"})
        self.assertEqual((r["n"], "us" in r), (0, False))

    def test_refused(self):
        self.assertEqual(self.run_(120)["n"], 120)
        with self.assertRaises(SystemExit, msg="home and away swapped"):
            self.run_(120, espn=(-6, 0, 2))
        with self.assertRaises(SystemExit, msg="a fifth of the games missing"):
            self.run_(120, drop=range(24))

    def test_a_failure_keeps_the_last_comparison(self):
        was, before = P.OUT, P.load("rivals.json.gz")
        names = ("accuracy.json.gz", "games-replay-2026-27.json.gz", "rivals.json.gz")
        with tempfile.TemporaryDirectory() as d:
            for f in names:
                with open(os.path.join(P.OUT, f), "rb") as a, open(os.path.join(d, f), "wb") as b:
                    b.write(a.read())
            P.OUT = d
            try:
                files = P.load("accuracy.json.gz")["files"]
                P.save("accuracy.json.gz", dict(files=[t for t in files if t["f"] == "games-replay-2026-27"]))
                with self.assertRaises(SystemExit):
                    P.rivals("2026-27", {}, {})
                self.assertEqual(P.load("rivals.json.gz"), before)
            finally:
                P.OUT = was

    def test_what_was_published(self):
        """EvanMiya's three seasons put together, and ours: rounding both scores can only add 1/6 to the squared miss."""
        p, f = P.PUBLISHED, {t["f"]: t for t in P.load("accuracy.json.gz")["files"]}
        self.assertEqual(p, P.load("rivals.json.gz")["published"])
        n = (5698, 5727, 5732)
        self.assertEqual(sum(n), p["n"])
        em = (sum(k * v * v for k, v in zip(n, (11.343, 11.382, 11.526))) / sum(n)) ** .5
        self.assertAlmostEqual(em, p["rows"][0]["miss"], delta=.0051)
        q = [f[f"games-replay-{s}"] for s in ("2023-24", "2024-25", "2025-26")]
        self.assertEqual(sum(t["n"] for t in q), p["us_n"])
        self.assertAlmostEqual((sum(t["n"] * t["miss"] ** 2 for t in q) / p["us_n"] + 1 / 6) ** .5, p["us"], delta=.011)

    def test_which_games_espn_is_asked_for(self):
        import bpi_pull as B
        fin = [dict(id="1", date="2026-11-03"), dict(id="2", date="2026-12-28"), dict(id="3", date="2026-12-28"), dict(id="4", date="2026-12-28")]
        have = {"2": dict(home_mov=1.0, at="x"), "3": dict(home_mov=1.0), "4": {}}
        self.assertEqual(B.wanted("2026-27", fin, have), ["1", "3"], "new, or held without its time; never one ESPN had nothing for")
        self.assertEqual(B.wanted("2024-25", [dict(id="1", date="2024-11-30"), dict(id="2", date="2024-12-01"), dict(id="3", date="2025-04-15")], {}), ["2"])


class Schedule(unittest.TestCase):
    def test_one_scoreboard_event(self):
        e = {"id": "9", "date": "2026-12-30T01:00Z", "status": {"type": {"name": "STATUS_SCHEDULED"}}, "competitions": [{
            "neutralSite": False, "broadcasts": [{"market": "national", "names": ["ACCN"]}], "venue": {"fullName": "Watsco Center", "address": {"city": "Coral Gables"}},
            "competitors": [{"homeAway": "home", "team": {"id": "2390"}}, {"homeAway": "away", "team": {"id": "152"}}]}]}
        r = P.sched_row(e)
        self.assertEqual((r["home"], r["away"], r["tv"], r["valid"], r["status"], r["city"]), ("2390", "152", ["ACCN"], True, "STATUS_SCHEDULED", "Coral Gables"))
        self.assertEqual(P.et_day(r["start"]), "2026-12-29", "a late tip belongs to its Eastern day")


if __name__ == "__main__":
    unittest.main(verbosity=1)
