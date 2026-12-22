"""B258: in the NBA's Rebounding, hustle and defended-shot tables, games played leaves games out.

    python3 pipeline/basketball/tests_b258.py

Three men's real rows from the Mac's upload of Dec 21 2026 (tables through Dec 20), and their real games. NBA.com's
Rebounding table lists only games with a rebound: LJ Cryer 6 of his 17, Carter Bryant 20 of 29, AJ Green 21 of 29. The
site divided the season's rebound chances by the possessions of that many of his first games. A game's possessions are
the Data Room's box-score estimate; minutes after Nov 21 are worked out from NBA.com's distance and speed for the day.
"""
import gzip
import json
import os
import sys
import tempfile
import types
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cloud_refresh as CR  # noqa: E402
import espn_shim as SH  # noqa: E402
import savant_engine as E  # noqa: E402
import track_windows as TW  # noqa: E402

S = "2026-27"
CRYER, BRYANT, GREEN = 1643018, 1642868, 1631260
# day, minutes, possessions
GAMES = {
    CRYER: [("10-21", 8.95, 19.1), ("10-24", 14.07, 29.9), ("10-26", 2.77, 5.6), ("10-30", 0.28, 0.6), ("11-01", 1.85, 3.8),
            ("11-02", 0.65, 1.4), ("11-05", 1.15, 2.5), ("11-09", 20.18, 41.0), ("11-11", 17.78, 35.9), ("11-13", 23.94, 49.9),
            ("11-16", 24.15, 49.5), ("11-18", 19.29, 40.3), ("11-19", 12.32, 25.0), ("11-22", 10.73, 19.5), ("11-27", 2.79, 5.9),
            ("12-10", 2.72, 5.8), ("12-16", 14.5, 30.6)],
    BRYANT: [("10-20", 6.48, 14.3), ("10-23", 4.3, 9.1), ("10-24", 10.12, 21.8), ("10-27", 16.97, 35.4), ("10-28", 4.97, 10.0),
             ("10-31", 11.05, 23.6), ("11-02", 14.38, 31.0), ("11-06", 3.28, 6.5), ("11-07", 17.23, 37.9), ("11-09", 14.17, 27.8),
             ("11-11", 15.27, 31.3), ("11-13", 19.1, 39.8), ("11-15", 4.77, 9.5), ("11-17", 2.05, 4.0), ("11-19", 12.56, 27.7),
             ("11-21", 20.08, 41.4), ("11-23", 12.05, 24.1), ("11-25", 13.79, 29.1), ("11-27", 13.22, 27.2), ("11-29", 23.98, 51.0),
             ("11-30", 22.67, 48.3), ("12-02", 25.28, 52.6), ("12-04", 13.79, 29.0), ("12-08", 16.63, 34.2), ("12-13", 31.29, 70.5),
             ("12-15", 26.71, 56.1), ("12-16", 28.03, 56.8), ("12-18", 19.92, 42.0), ("12-20", 29.98, 62.3)],
    GREEN: [("10-21", 15.4, 33.2), ("10-23", 16.99, 39.6), ("10-24", 19.12, 43.9), ("10-26", 20.3, 42.7), ("10-28", 24.0, 50.8),
            ("10-31", 20.45, 44.9), ("11-02", 23.53, 48.9), ("11-04", 20.18, 40.2), ("11-06", 23.84, 51.3), ("11-08", 17.74, 33.5),
            ("11-10", 7.72, 14.5), ("11-11", 7.8, 16.5), ("11-13", 8.17, 16.7), ("11-15", 6.3, 13.9), ("11-18", 14.27, 31.9),
            ("11-21", 11.61, 24.6), ("11-23", 0.0, 0.0), ("11-25", 4.69, 9.6), ("11-27", 4.64, 9.8), ("11-28", 23.39, 47.5),
            ("11-30", 22.4, 47.7), ("12-02", 20.61, 42.7), ("12-06", 17.87, 38.4), ("12-10", 14.24, 29.6), ("12-12", 15.08, 32.1),
            ("12-14", 21.59, 42.8), ("12-16", 16.51, 35.8), ("12-18", 19.98, 43.2), ("12-20", 18.7, 39.0)]}
# NBA.com's rows. {window (0 = season): {player: (GP, MIN, ...)}}
REB = {0: {CRYER: (6, 104, 10, 21), BRYANT: (20, 374, 67, 148), GREEN: (21, 391, 46, 118)},       # REB, REB_CHANCES
       10: {CRYER: (1, 15, 4, 5), BRYANT: (8, 189, 35, 77), GREEN: (10, 178, 22, 56)},
       25: {CRYER: (5, 95, 9, 19), BRYANT: (18, 347, 65, 140), GREEN: (17, 311, 37, 95)}}
REB[75] = REB[0]
TOUCH = {0: {CRYER: (17, 178, 371), BRYANT: (29, 456, 490), GREEN: (29, 459, 541)},
         10: {CRYER: (3, 19, 52), BRYANT: (10, 222, 209), GREEN: (10, 178, 225)},
         25: {CRYER: (16, 169, 347), BRYANT: (24, 412, 438), GREEN: (24, 364, 433)}}
TOUCH[75] = TOUCH[0]
MISC = {0: {CRYER: (17, 177.89), BRYANT: (29, 456.26), GREEN: (29, 459.44)},
        10: {CRYER: (3, 19.48), BRYANT: (10, 238.43), GREEN: (10, 191.94)},
        25: {CRYER: (15, 154.87), BRYANT: (24, 411.6), GREEN: (24, 363.64)}}
MISC[75] = MISC[0]
HUSTLE = {CRYER: (8, 141, 1), BRYANT: (27, 448, 26), GREEN: (28, 459, 13)}                          # deflections
RIM = {0: {CRYER: (9, 3, .178), BRYANT: (28, 46, .029), GREEN: (28, 37, -.029)},                    # FGA_LT_06, PLUSMINUS
       10: {BRYANT: (10, 28, 0.0), GREEN: (10, 20, .029)},
       25: {CRYER: (7, 3, .178), BRYANT: (23, 43, .033), GREEN: (23, 30, -.008)}}
RIM[75] = RIM[0]


def total(pid):
    return sum(g[2] for g in GAMES[pid])


def tables():
    pg = pd.DataFrame([dict(PLAYER_ID=p, PLAYER_NAME=str(p), TEAM_ID=7, TEAM_ABBREVIATION="AAA", GAME_ID=f"{p}-{d}",
                            GAME_DATE=f"2026-{d}", MIN=m, PTS=0, AST=0, REB=0) for p, gs in GAMES.items() for d, m, _ in gs])
    parsed = [dict(g=dict(gid=f"{p}-{d}"), pcred={str(p): (po, po)}) for p, gs in GAMES.items() for d, _, po in gs]
    return types.SimpleNamespace(parsed=parsed, idmap={str(p): p for p in GAMES}, player_games=lambda: pg, unmapped=set())


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.params = {}
        self.real = E.call
        E.call = self.grab                       # the requests are the engine's own, so the files get its cache keys
        for n in (None, 10, 25, 75):
            k = n or 0
            self.save(lambda: E.load_track("Rebounding", n, S),
                      [dict(PLAYER_ID=p, GP=g, MIN=m, REB=r, REB_CHANCES=c) for p, (g, m, r, c) in REB[k].items()])
            self.save(lambda: E.load_track("Possessions", n, S),
                      [dict(PLAYER_ID=p, GP=g, MIN=m, TOUCHES=t) for p, (g, m, t) in TOUCH[k].items()])
            self.save(lambda: self.misc(n), [dict(PLAYER_ID=p, GP=g, MIN=m, PFD=1) for p, (g, m) in MISC[k].items()])
            self.save(lambda: E.load_ptdefend(n, S),
                      [dict(CLOSE_DEF_PERSON_ID=p, GP=g, G=g, FGA_LT_06=a, PLUSMINUS=d) for p, (g, a, d) in RIM[k].items()])
        self.save(lambda: E.load_hustle(S), [dict(PLAYER_ID=p, G=g, MIN=m, DEFLECTIONS=d) for p, (g, m, d) in HUSTLE.items()])
        self.start()

    def tearDown(self):
        E.call = self.real
        self.tmp.cleanup()

    def misc(self, n):
        import ext_fetch as F
        from nba_api.stats.endpoints import leaguedashplayerstats as L
        return E.call(L.LeagueDashPlayerStats, E._ln(dict(season=S, season_type_all_star=F.ST,
                      measure_type_detailed_defense="Misc", per_mode_detailed="Totals"), n))

    def grab(self, Endpoint, params, frame=0, use_cache=True):
        self.last = (Endpoint.__name__, dict(params))
        raise LookupError

    def save(self, ask, rows):
        try:
            ask()
        except LookupError:
            pass
        self.write(*self.last, rows)

    def write(self, name, params, rows):
        with gzip.open(os.path.join(self.tmp.name, E._key(name, params, 0) + ".json.gz"), "wt") as f:
            f.write(pd.DataFrame(rows).to_json(orient="columns"))

    def start(self, mirror=None):
        self.shim = SH.Shim(S, tables(), self.tmp.name, tracking_dir=self.tmp.name, mac_through="2026-12-20", mirror=mirror)
        E.call = lambda K, params, frame=0, use_cache=True: self.shim.frames(K.__name__, params, [frame])[frame]


class Season(Case):
    def test_rebound_chances_over_the_games_he_played(self):
        """By hand, chances / possessions * 75: Cryer 21 / 366.3, Bryant 148 / 954.3, Green 118 / 965.3. As published
        on Dec 22 2026: 25.0, 22.6 and 13.4."""
        r = E.load_track("Rebounding", None, S)
        for pid, per75 in ((CRYER, 4.3), (BRYANT, 11.6), (GREEN, 9.2)):
            self.assertAlmostEqual(r.loc[pid].WCE_POSS, total(pid), 1)
            self.assertEqual(round(r.loc[pid].REB_CHANCES / E.track_poss(r.loc[pid], None) * 75, 1), per75)

    def test_the_same_possessions_as_his_touches(self):
        r, t = E.load_track("Rebounding", None, S), E.load_track("Possessions", None, S)
        self.assertEqual(r.WCE_POSS.to_dict(), t.WCE_POSS.to_dict())

    def test_hustle_too(self):
        h = E.load_hustle(S)                       # Cryer: 8 of 17 games have a hustle row
        for pid in GAMES:
            self.assertAlmostEqual(h.loc[pid].WCE_POSS, total(pid), 1)

    def test_hustle_from_the_mirror_counts_the_mirrors_games(self):
        def answer(name, params):
            if name == "LeagueHustleStatsPlayer":
                return pd.DataFrame([dict(PLAYER_ID=CRYER, G=8, MIN=141, DEFLECTIONS=1)])
            if params.get("pt_measure_type") == "Possessions" and not params.get("last_n_games"):
                return pd.DataFrame([dict(PLAYER_ID=CRYER, GP=17, MIN=178, TOUCHES=371)])
        for f in os.listdir(self.tmp.name):        # the Mac's copy is gone
            os.remove(os.path.join(self.tmp.name, f))
        self.start(types.SimpleNamespace(updated="2026-12-21", answer=answer))
        self.assertAlmostEqual(E.load_hustle(S).loc[CRYER].WCE_POSS, total(CRYER), 1)

    def test_nothing_that_counts_his_games(self):
        """No Possessions table in the upload: his whole season's possessions, not his first six games', and an alarm."""
        for n in (None, 10, 25, 75):
            E.call = self.grab
            self.save(lambda: E.load_track("Possessions", n, S), [])
        self.start()
        r = E.load_track("Rebounding", None, S).loc[CRYER]
        self.assertEqual(E.track_poss(r, 366.3), 366.3)
        said = []
        with tempfile.TemporaryDirectory() as d:
            CR.windows_gate(dict(data={S: dict(players=[])}), S, d, said.append, self.shim.windows())
        self.assertIn("track Rebounding table leaves games out", said[0])


class Windows(Case):
    def test_twenty_games_with_a_rebound_are_not_a_twenty_game_season(self):
        """Bryant has played 29: his season is not his last 25. (Published Dec 22 2026: the season's number.)"""
        r = E.load_track("Rebounding", 25, S)
        self.assertTrue(pd.isna(r.loc[BRYANT].REB_CHANCES))
        self.assertEqual(r.loc[CRYER].REB_CHANCES, 21)            # 17 games: his last 25 are his season
        self.assertAlmostEqual(r.loc[CRYER].WCE_POSS, total(CRYER), 1)

    def test_the_nbas_ten_are_his_ten_when_he_rebounded_in_all_ten(self):
        r = E.load_track("Rebounding", 10, S)
        self.assertEqual((r.loc[GREEN].GP, r.loc[GREEN].REB_CHANCES), (10, 56))
        self.assertTrue(pd.isna(r.loc[BRYANT].REB_CHANCES))       # 8 with a rebound: which ten games is not known
        self.assertTrue(pd.isna(r.loc[CRYER].REB_CHANCES))        # 6 with a rebound, but 17 games

    def test_rim_defense(self):
        d = E.load_ptdefend(10, S)
        self.assertNotIn(CRYER, d.index)                          # 9 games with a defended shot, but 17 games
        self.assertEqual(d.loc[BRYANT].FGA_LT_06, 28)
        d = E.load_ptdefend(25, S)
        self.assertEqual(d.loc[CRYER].FGA_LT_06, 3)
        self.assertNotIn(BRYANT, d.index)
        self.assertEqual(self.shim.windows().off, [])

    def test_a_longer_window_with_exactly_ten_of_his_games(self):
        """The NBA's last-25 table holds ten of his games, nine of them with a defended shot: it is his last ten."""
        t = TW.Windows({}, {}, None, None)
        rows = {1: dict(GP=9), 2: dict(GP=10), 3: dict(GP=25), 4: dict(GP=9)}
        t._window_games(rows, 25, {1: (10, 0.0), 2: (12, 0.0), 3: (24, 0.0)})
        self.assertEqual({p: r["GP"] for p, r in rows.items()}, {1: 10, 2: 12, 3: 25, 4: None})


def docs(rebounds, behind=0, n=100):
    """Made-up file: n men, 1,300 possessions behind their touches, `rebounds(i)` behind their rebound chances."""
    ps = [dict(id=i, name=f"P{i}", m=dict(gmsc=dict(season=dict(v=10, n=30)))) for i in range(n)]
    ext = dict(keys=["tch75", "rebch75"], players={str(i): dict(season=[[60.0, 1300], [9.0, rebounds(i) - behind]]) for i in range(n)})
    return dict(data={S: dict(players=ps)}), ext


class Gate(unittest.TestCase):
    def test_quiet_when_the_games_agree(self):
        self.assertEqual(TW.check(*docs(lambda i: 1300), S), [])

    def test_a_table_days_behind_for_everybody_is_not_a_fault(self):
        self.assertEqual(TW.check(*docs(lambda i: 1300, behind=250), S), [])

    def test_some_mens_games_left_out(self):
        got = TW.check(*docs(lambda i: 700 if i < 20 else 1300), S)
        self.assertEqual(len(got), 1)
        self.assertIn("rebch75: 20 of 100 players' season rate is over too few possessions", got[0])

    def test_the_refresh_alarms(self):
        sv, ext = docs(lambda i: 700 if i < 20 else 1300)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "savant-ext", "s"))
            json.dump(ext, open(os.path.join(d, "savant-ext", "s", f"{S}.json"), "w"))
            said = []
            CR.windows_gate(sv, S, d, said.append)
        self.assertEqual(len(said), 1)
        self.assertIn("too few possessions", said[0])


if __name__ == "__main__":
    unittest.main()
