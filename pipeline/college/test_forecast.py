"""test_forecast.py: the game forecast (forecast.py) uses only what was known, adds up by hand, and beats the ratings it
starts beside.

    python3 test_forecast.py        about a minute and a half, committed files only
"""
import unittest

import numpy as np
import pandas as pd

import config as C
import forecast as F
import ratings as RT

SEASON = "2025-26"
GM = F.games(SEASON)


class OnlyThePast(unittest.TestCase):
    """forecast.scrambled: the future deleted, the day's own results and box scores replaced by noise."""

    def test_nothing_moves(self):
        for job in ((SEASON, "2025-11-04"), (SEASON, "2025-12-13")):
            _, _, n, moved = F.scrambled(job)
            self.assertGreater(n, 15)
            self.assertLess(moved, 1e-6, job)

    def test_it_would_catch_a_leak(self):
        was = F.Season.morning
        F.Season.morning = lambda S, day, solver=None: F.rate(S.clean[S.gm.date <= day], day, S.prior(day), solver)
        try:
            self.assertGreater(F.scrambled((SEASON, "2025-12-13"))[3], 1.0)
        finally:
            F.Season.morning = was

    def test_a_seasons_weights_come_from_before_it(self):
        """Its own results changed, a season's LAYER and buildings must not be."""
        rng = np.random.default_rng(1)
        n = 400
        z = {s: pd.DataFrame({**{c: rng.normal(size=n) for c in F.LAYER}, "home": 1.0, "early": .1, "h": "1", "a": "2", "tot": 140 + rng.normal(size=n), "points": 140., "actual": rng.normal(size=n), "season": s})
             for s in ("2022-23", "2023-24", "2024-25")}
        a = F.judged(z, "2024-25")[1]
        z["2024-25"] = z["2024-25"].assign(actual=99.0, points=0.0)
        self.assertEqual(a, F.judged(z, "2024-25")[1])

    def test_no_forecast_after_a_missing_season(self):
        with self.assertRaises(ValueError):
            F.Forecast("2013-14").of("2013-14")

    def test_last_seasons_weights_are_refused(self):
        self.assertEqual(F.model(C.CURRENT)["season"], C.CURRENT)
        with self.assertRaises(SystemExit):
            F.model("2099-00")


class ByHand(unittest.TestCase):
    """Two teams, no history, one neutral game, 80-70 in 70 possessions: 14.2857 per 100. The prior is worth
    8 x 79/80 = 7.9 games of zero, so each rating is 14.2857 / (2 + 7.9) = 1.4430 from average, and the margin is
    2.8860 per 100, or 2.0202 points in 70 possessions."""
    G = pd.DataFrame([dict(gid="1", date="2025-11-03", home="A", away="B", neutral=True, hp=80, ap=70, poss=70.0, minutes=40)])
    Z = {"A": (107.0, 107.0, 70.0), "B": (107.0, 107.0, 70.0)}

    def test_second_solver(self):
        r, lg, lt = F.ridge(self.G, "2025-11-04", self.Z)
        self.assertAlmostEqual(r.net["A"], 1.4430, places=3)
        self.assertAlmostEqual(r.net["B"], -1.4430, places=3)
        hp, ap, poss = F.points(r, lg, lt, ["A"], ["B"], [True])
        self.assertAlmostEqual(hp[0] - ap[0], 2.0202, places=2)
        self.assertAlmostEqual(RT.predict(r, lg, lt, "A", "B", True), hp[0] - ap[0], places=9)

    def test_shooting_luck(self):
        """A made 10 of 20 threes: 10 - .342 x 20 = 3.16 more than usual, 9.48 points, 45% of it is 4.266. It made 5 of 10
        free throws: 2.15 fewer than usual, 40% of it is .86. So 80 counts as 80 - 4.266 + .86 = 76.594. B has no box score."""
        lg = pd.DataFrame([dict(gid="1", team="A", fg3m=4, fg3a=8, ftm=5, fta=10), dict(gid="1", team="A", fg3m=6, fg3a=12, ftm=0, fta=0)])
        x = F.without_luck(self.G, lg)
        self.assertAlmostEqual(x.hp[0], 76.594, places=6)
        self.assertEqual(x.ap[0], 70)

    def test_the_layer(self):
        L = dict(w=dict.fromkeys(F.LAYER, 0.0) | dict(m=1.1, home=2.0, back_to_back=-1.5), var=[100.0, 44.0])
        x = pd.DataFrame([dict.fromkeys(F.LAYER, 0.0) | dict(m=5.0, home=1.0, back_to_back=1.0, early=1.0)])
        m, sd, w = F.apply(x, L)
        self.assertAlmostEqual(m[0], 6.0)
        self.assertAlmostEqual(sd[0], 12.0)
        self.assertAlmostEqual(w[0], .69146, places=5)      # a half standard deviation

    def test_miles(self):
        p = F.places()
        self.assertTrue(5 < F.miles(p["150"], p["153"]) < 12, "Duke to North Carolina")
        self.assertTrue(2300 < F.miles(p["2390"], p["26"]) < 2400, "Miami to UCLA")
        self.assertEqual([p[t][2] for t in ("2751", "36", "150")], [1, 1, 0], "Wyoming and Colorado State are high, Duke is not")

    def test_every_team_has_a_place(self):
        p = F.places()
        self.assertEqual([t for t in F.Forecast(C.CURRENT).net[C.CURRENT] if t not in p], [])

    def test_the_sites_ratings_did_not_move(self):
        """ratings.fit gained `fade`; left alone it is the 13 games it always was."""
        g, (base, _, _) = GM[GM.date < "2025-12-15"], F.last_prior(SEASON)
        a, b = RT.fit(g, "2025-12-15", base)[0], RT.fit(g, "2025-12-15", base, fade=13.0)[0]
        pd.testing.assert_frame_equal(a, b)
        self.assertGreater((a.net - RT.fit(g, "2025-12-15", base, fade=80.0)[0].net).abs().max(), 0.5)


class GoodEnough(unittest.TestCase):
    """The gate, over a finished season with the committed weights (ten numbers from 59,896 games, this season's among them;
    `forecast.py test` is the one that holds each season out)."""

    @classmethod
    def setUpClass(cls):
        L = F.model(C.CURRENT)
        cls.x, cls.y = F.replay(SEASON), F.replay(SEASON, solver=F.ridge)
        cls.x["pred"], cls.x["sd"], cls.x["win"] = F.apply(cls.x, L)
        cls.old = cls.x.gid.map(F.site(SEASON))

    def test_every_game_is_predicted(self):
        self.assertEqual(sorted(self.x.gid), sorted(GM.gid))
        self.assertTrue(np.isfinite(self.x[["pred", "sd", "win", *F.LAYER]].astype(float)).all().all())
        self.assertLess(self.x.pred.abs().max(), 75)

    def test_beats_the_sites_ratings(self):
        e, o, nov = self.x.pred - self.x.actual, self.old - self.x.actual, self.x.date < "2025-12-01"
        self.assertLess(F.rmse(e), F.rmse(o) - 0.5)
        self.assertLess(F.rmse(e[nov]), F.rmse(o[nov]) - 1.0)

    def test_two_solvers(self):
        self.assertGreater(np.corrcoef(self.x.m, self.y.m)[0, 1], 0.995)
        self.assertLess(abs(F.rmse(self.x.m - self.x.actual) - F.rmse(self.y.m - self.y.actual)), 0.08)

    def test_home_court(self):
        self.assertLess(abs((self.x.pred - self.x.actual)[self.x.home == 1].mean()), 0.75)

    def test_the_odds_mean_what_they_say(self):
        for lo, hi, n, said, won in F.calibration(self.x):
            self.assertGreater(n, 500)
            self.assertLess(abs(said - won), 4.0, f"favorites {lo} to {hi}%")

    def test_not_better_than_the_closing_line(self):
        """No honest model beats the closing line by much. If this one does, look for a leak."""
        k = self.x[self.x.spread.notna()]
        self.assertGreater(F.rmse(k.pred - k.actual), F.rmse(-k.spread - k.actual) - 0.05)


if __name__ == "__main__":
    unittest.main(verbosity=1)
