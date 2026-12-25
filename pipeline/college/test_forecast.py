"""test_forecast.py: the predictive rating (forecast.py) uses only what was known, and beats the rating it starts from.

    python3 test_forecast.py        about 20 seconds, committed files only
"""
import unittest

import numpy as np
import pandas as pd

import forecast as F
import ratings as RT

SEASON = "2025-26"
FC = F.Forecast(SEASON)
GM = F.games(SEASON)
BASE, LG, LT = F.last_prior(SEASON)
TABLE, SCORE = FC.of(SEASON)
PRIOR = F.to_prior(SCORE(TABLE), BASE, LG, LT)


class OnlyThePast(unittest.TestCase):
    def test_later_games_change_nothing(self):
        cut = "2025-11-20"
        a = F.replay(GM[GM.date <= cut], lambda d: PRIOR)
        g = GM[GM.date <= "2025-12-05"].copy()
        g.loc[g.date > cut, ["hp", "ap"]] = [50, 110]
        b = F.replay(g, lambda d: PRIOR)
        b = b[b.date <= cut]
        self.assertGreater(len(a), 500)
        self.assertEqual(list(a.gid), list(b.gid))
        np.testing.assert_array_equal(a.pred.values, b.pred.values)

    def test_this_seasons_numbers_do_not_reach_its_forecast(self):
        G = F.Forecast(SEASON)
        f = G.pl[SEASON]
        f[F.V.FEATS] = 99.0                       # every rate, his minutes and his team's results
        f["share"], f["min"] = 0.5, 1000.0
        G.net[SEASON] = {t: 0.0 for t in G.net[SEASON]}
        G.tr[SEASON] = G._team_rows(SEASON)
        t, score = G.of(SEASON)
        x, y = SCORE(TABLE), score(t)
        self.assertEqual(set(x), set(y))
        self.assertLess(max(abs(x[k] - y[k]) for k in x), 1e-9)

    def test_no_forecast_after_a_missing_season(self):
        with self.assertRaises(ValueError):
            F.Forecast("2013-14").of("2013-14")


class ByHand(unittest.TestCase):
    """Two teams, no history, one neutral game, 80-70 in 70 possessions: 14.2857 per 100. The prior is worth
    8 x 79/80 = 7.9 games of zero, so each rating is 14.2857 / (2 + 7.9) = 1.4430 from average, and the margin is
    2.8860 per 100, or 2.0202 points in 70 possessions."""
    G = pd.DataFrame([dict(gid="1", date="2025-11-03", home="A", away="B", neutral=True, hp=80, ap=70, poss=70.0, minutes=40)])
    Z = {"A": (107.0, 107.0, 70.0), "B": (107.0, 107.0, 70.0)}

    def test_second_solver(self):
        r, lg, lt = F.ridge(self.G, "2025-11-04", self.Z)
        self.assertAlmostEqual((r.adjo - r.adjd)["A"], 1.4430, places=3)
        self.assertAlmostEqual((r.adjo - r.adjd)["B"], -1.4430, places=3)
        self.assertAlmostEqual(RT.predict(r.assign(net=0), lg, lt, "A", "B", True), 2.0202, places=2)

    def test_fade(self):
        """The prior's games: 8 before a team has played, 4 at game 40, none from game 80."""
        k = [F.P["prior_games"] * max(0, (F.P["fade"] - g) / F.P["fade"]) for g in (0, 40, 80, 90)]
        self.assertEqual(k, [8.0, 4.0, 0.0, 0.0])

    def test_the_sites_ratings_did_not_move(self):
        """ratings.fit gained `fade`; left alone it is the 13 games it always was."""
        g = GM[GM.date < "2025-12-15"]
        a, b = RT.fit(g, "2025-12-15", BASE)[0], RT.fit(g, "2025-12-15", BASE, fade=13.0)[0]
        pd.testing.assert_frame_equal(a, b)
        self.assertGreater((a.net - RT.fit(g, "2025-12-15", BASE, fade=80.0)[0].net).abs().max(), 0.5)


class GoodEnough(unittest.TestCase):
    """The gate: over a finished season the forecast must beat the site's own ratings, two solvers must agree, and
    the odds must mean what they say."""

    @classmethod
    def setUpClass(cls):
        cls.r = {h: p for _, h, p in F.many([(SEASON, h, {}) for h in ("now", "full", "second")])}

    def test_every_game_is_predicted(self):
        for p in self.r.values():
            self.assertEqual(len(p), len(GM))
            self.assertTrue(np.isfinite(p.pred).all())
            self.assertLess(p.pred.abs().max(), 75)

    def test_beats_todays_ratings(self):
        self.assertLess(F.rmse(self.r["full"]), F.rmse(self.r["now"]) - 0.3)
        nov = lambda p: p[p.date < "2025-12-01"]  # noqa: E731
        self.assertLess(F.rmse(nov(self.r["full"])), F.rmse(nov(self.r["now"])) - 1.0)

    def test_two_solvers(self):
        a, b = self.r["full"], self.r["second"]
        self.assertGreater(np.corrcoef(a.pred, b.pred)[0, 1], 0.99)
        self.assertLess(abs(F.rmse(a) - F.rmse(b)), 0.08)

    def test_home_court(self):
        p = self.r["full"]
        self.assertLess(abs((p.pred - p.actual)[~p.neutral].mean()), 0.75)

    def test_worse_than_the_closing_line(self):
        """No honest model beats the closing line by much. If this one does, look for a leak."""
        p = self.r["full"][self.r["full"].spread.notna()]
        self.assertGreater(F.rmse(p), float(np.sqrt(((-p.spread - p.actual) ** 2).mean())) - 0.05)


if __name__ == "__main__":
    unittest.main(verbosity=1)
