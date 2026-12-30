"""B212: the NBA's Last 10 is the team's last ten games; the possessions under it were the player's own last ten.

    python3 pipeline/basketball/tests_b212.py

The shim is the real one, over a small made-up season: TEN's man plays every game, TWO's man missed his team's games
before the last two, FEW's man has eight games in all. The hand-checked case is Jaylen Brown on Dec 21 2026, his last
ten games' lines as the day-by-day tables had them.
"""
import gzip
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import espn_shim as SH  # noqa: E402
import savant_engine as E  # noqa: E402

S = "2026-27"
TEN, TWO, FEW, NEW = 1, 2, 3, 4         # NEW: eleven games, the NBA's row for him covers nine, no day-by-day tables
POSS = 60.0
COLS = ["date", "player_id", "player", "team", "touches", "fc_touches", "poss_min", "elbow_touches", "post_touches",
        "paint_touches", "touch_sec", "dribbles", "drives", "drive_fgm", "drive_fga", "drive_ftm", "drive_fta", "drive_pts",
        "drive_passes", "drive_ast", "drive_tov", "drive_pf"]


def day(i):
    return f"2026-11-{i:02d}"


def touches(pid, i):
    return 40 + i if pid == TWO else 50


def games():
    """{player: [game days]}: TEN 1-20, TWO 1-12 then 19-20, FEW 13-20, NEW 10-20."""
    return {TEN: list(range(1, 21)), TWO: [*range(1, 13), 19, 20], FEW: list(range(13, 21)), NEW: list(range(10, 21))}


def nba_row(pid, days):
    t = float(sum(touches(pid, i) for i in days))
    return dict(PLAYER_ID=pid, PLAYER_NAME=f"P{pid}", TEAM_ID=7, TEAM_ABBREVIATION="AAA", GP=len(days), W=1, L=1,
                MIN=30.0 * len(days), POINTS=20.0 * len(days), TOUCHES=t, FRONT_CT_TOUCHES=t, TIME_OF_POSS=t / 10,
                AVG_SEC_PER_TOUCH=3.0, AVG_DRIB_PER_TOUCH=2.0, PTS_PER_TOUCH=0.5, ELBOW_TOUCHES=1.0, POST_TOUCHES=1.0,
                PAINT_TOUCHES=1.0, DRIVES=t / 5)


def write(folder, params, rows, name="LeagueDashPtStats"):
    with gzip.open(os.path.join(folder, E._key(name, params, 0) + ".json.gz"), "wt") as f:
        f.write(pd.DataFrame(rows).to_json(orient="columns"))


def season_params(measure):
    got = {}

    def grab(Endpoint, params, frame=0, use_cache=True):
        got.update(params)
        raise LookupError
    with mock.patch.object(E, "call", grab):
        for ln in (None,):
            try:
                E.load_track(measure, ln, S)
            except LookupError:
                pass
    return dict(got)


def bundle(folder, ok=True):
    os.makedirs(os.path.join(folder, "games"), exist_ok=True)
    rows = []
    for pid, days in games().items():
        if pid == NEW:
            continue
        for i in days:
            t = touches(pid, i)
            rows.append([day(i), pid, f"P{pid}", "AAA", t, t, t / 10, 0, 0, 0, 3 * t, 2 * t, t / 5, *[0] * 9])
    with gzip.open(os.path.join(folder, "games", f"{S}.json.gz"), "wt") as f:
        json.dump(dict(season=S, through=day(20), check={"ok": ok}, columns=COLS, rows=rows), f)


def tables():
    pg = pd.DataFrame([dict(PLAYER_ID=pid, PLAYER_NAME=f"P{pid}", TEAM_ID=7, TEAM_ABBREVIATION="AAA", GAME_ID=f"g{i:02d}",
                            GAME_DATE=day(i), MIN=30.0, PTS=20, AST=5, REB=5) for pid, days in games().items() for i in days])
    parsed = [dict(g=dict(gid=g), pcred={str(p): (POSS, POSS) for p in x.PLAYER_ID}) for g, x in pg.groupby("GAME_ID")]
    return types.SimpleNamespace(parsed=parsed, idmap={str(p): p for p in games()}, player_games=lambda: pg, unmapped=set())


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        bundle(d)
        for measure in ("Possessions", "Drives"):
            p = season_params(measure)
            write(d, p, [nba_row(pid, days) for pid, days in games().items()])
            for n in (10, 25, 75):                # the NBA's: a man's games among his TEAM's last n (days 1 to 20)
                write(d, {**p, "last_n_games": n},
                      [nba_row(pid, [i for i in days if i > 20 - n][: 9 if pid == NEW else None]) for pid, days in games().items()])
        self.shim = SH.Shim(S, tables(), d, tracking_dir=d, mac_through=day(20))
        self.real = E.call
        E.call = lambda K, params, frame=0, use_cache=True: self.shim.frames(K.__name__, params, [frame])[frame]

    def tearDown(self):
        E.call = self.real
        self.tmp.cleanup()

    def per75(self, pid, n, col="TOUCHES", measure="Possessions"):
        r = E.load_track(measure, n, S).loc[pid]
        return r[col] / E.track_poss(r, None) * 75


class Windows(Case):
    def test_a_man_who_missed_games_gets_his_own_last_ten(self):
        r = E.load_track("Possessions", 10, S).loc[TWO]
        his = games()[TWO][-10:]
        self.assertEqual(r.GP, 10)                                    # the NBA's row has 2
        self.assertEqual(r.TOUCHES, sum(touches(TWO, i) for i in his))
        self.assertEqual(r.WCE_POSS, 10 * POSS)
        self.assertAlmostEqual(self.per75(TWO, 10), sum(40 + i for i in his) / 600 * 75)

    def test_the_nbas_row_stands_when_it_is_his_window(self):
        r = E.load_track("Possessions", 10, S).loc[TEN]
        self.assertEqual((r.GP, r.TOUCHES, r.WCE_POSS), (10, 500, 600))
        self.assertEqual(self.shim.windows().used[("track Possessions", 10)], {"nba": 1, "games": 1, "season": 1, "blank": 1})

    def test_no_more_games_than_the_window_is_the_season(self):
        s = E.load_track("Possessions", None, S)
        for pid, n in ((FEW, 10), (FEW, 25), (TWO, 25), (TEN, 25), (TEN, 75), (NEW, 25)):
            w = E.load_track("Possessions", n, S).loc[pid]
            self.assertEqual((w.GP, w.TOUCHES, w.WCE_POSS), (s.loc[pid].GP, s.loc[pid].TOUCHES, s.loc[pid].WCE_POSS), (pid, n))

    def test_a_window_nothing_covers_is_blank_not_zero(self):
        r = E.load_track("Possessions", 10, S).loc[NEW]
        self.assertTrue(pd.isna(r.TOUCHES) and pd.isna(r.GP))
        self.assertEqual(self.shim.windows().off, [])

    def test_day_by_day_tables_that_failed_their_check_are_not_used(self):
        bundle(self.tmp.name, ok=False)
        r = E.load_track("Possessions", 10, S).loc[TWO]
        self.assertTrue(pd.isna(r.TOUCHES))

    def test_hustle_alone_off_does_not_blank_the_camera_windows(self):
        # B640: every camera total matched; nothing here reads a hustle column
        p = os.path.join(self.tmp.name, "games", f"{S}.json.gz")
        doc = json.load(gzip.open(p, "rt"))
        good = dict(ok=False, off=320, compared=31722, through=day(20), tables_off=["hustle"])
        for check, blank in ((good, False), ({**good, "tables_off": ["drives", "hustle"]}, True), ({**good, "why": "no totals"}, True),
                             ({**good, "compared": 0}, True), ({**good, "through": day(19)}, True)):
            with gzip.open(p, "wt") as f:
                json.dump({**doc, "check": check}, f)
            self.shim = SH.Shim(S, tables(), self.tmp.name, tracking_dir=self.tmp.name, mac_through=day(20))
            r = E.load_track("Possessions", 10, S).loc[TWO]
            self.assertEqual(bool(pd.isna(r.TOUCHES)), blank, check)

    def test_a_game_he_did_not_play_is_not_in_his_window(self):
        # B641: DeAndre Jordan, Nov 29 2026: 11 games in the Misc and shot tables, 10 in the box scores, the same 137 minutes
        import track_windows as TW
        w = TW.Windows({9: [dict(date=day(i), min=13.7, pts=2, ast=0, reb=4, poss=30.0) for i in range(1, 11)]}, {}, None, None)
        w.whole = {9: (11, 137.0)}
        self.assertEqual((w.count(9, 11), w.count(9, 10), w.count(9, 4)), (10, 10, 4))
        w.whole = {9: (11, 151.0)}                    # an eleventh game with minutes: the box scores are the ones behind
        self.assertEqual(w.count(9, 11), 11)
        w.whole = {}                                  # no Misc table: the row is taken at its word
        self.assertEqual((w.count(9, 11), w.count(8, 11)), (11, 11))

    def test_a_day_with_no_number_is_not_a_zero(self):
        p = os.path.join(self.tmp.name, "games", f"{S}.json.gz")
        doc = json.load(gzip.open(p, "rt"))
        for r in doc["rows"]:
            if r[1] == TWO and r[0] == day(19):
                r[COLS.index("touches")] = None
        with gzip.open(p, "wt") as f:
            json.dump(doc, f)
        self.assertTrue(pd.isna(E.load_track("Possessions", 10, S).loc[TWO].TOUCHES))
        self.assertAlmostEqual(self.per75(TWO, 10, "DRIVES", "Drives"), sum((40 + i) / 5 for i in games()[TWO][-10:]) / 600 * 75)

    def test_a_season_row_is_divided_by_the_games_it_covers(self):
        t = self.shim.t.player_games()
        extra = t[t.PLAYER_ID == TEN].tail(1).assign(GAME_ID="g21", GAME_DATE=day(21))     # played since the upload
        self.shim.t.player_games = lambda: pd.concat([t, extra])
        self.shim.t.parsed.append(dict(g=dict(gid="g21"), pcred={str(TEN): (POSS, POSS)}))
        self.assertEqual(E.load_track("Possessions", None, S).loc[TEN].WCE_POSS, 20 * POSS)
        self.assertEqual(E.load_track("Possessions", 10, S).loc[TEN].WCE_POSS, 10 * POSS)

    def test_a_traded_mans_two_rows_are_one(self):
        import track_windows as TW
        w = TW.Windows({9: [dict(date=day(i), min=30.0, pts=20, ast=5, reb=5, poss=POSS) for i in range(1, 7)]}, {}, None, None)
        df = w.season("LeagueDashPtStats", dict(pt_measure_type="Possessions"),
                      pd.DataFrame([{**nba_row(TEN, range(1, 3)), "PLAYER_ID": 9}, {**nba_row(TEN, range(3, 7)), "PLAYER_ID": 9}]))
        self.assertEqual((len(df), df.GP[0], df.TOUCHES[0], df.WCE_POSS[0]), (1, 6, 300, 360))
        self.assertAlmostEqual(df.AVG_SEC_PER_TOUCH[0], 3.0)

    def test_finished_seasons_keep_their_own_possessions(self):
        self.assertEqual(E.track_poss(pd.Series(dict(TOUCHES=5)), 640.0), 640.0)


# Jaylen Brown's last ten games through Dec 17 2026: date, minutes, points, assists, rebounds, possessions, then
# NBA.com's touches, drives and potential assists for the day.
BROWN = [("2026-11-04", 36.80, 30, 1, 7, 77.6, 60, 13, 3), ("2026-11-06", 34.00, 20, 5, 5, 73.2, 56, 16, 11),
         ("2026-11-08", 34.94, 29, 4, 7, 73.2, 57, 16, 5), ("2026-11-10", 25.82, 13, 2, 5, 52.0, 42, 16, 7),
         ("2026-11-12", 35.52, 18, 2, 6, 73.1, 53, 20, 8), ("2026-11-15", 32.47, 31, 2, 2, 69.4, 66, 18, 4),
         ("2026-11-16", 33.25, 31, 4, 13, 70.9, 60, 12, 7), ("2026-11-23", 29.37, 20, 4, 2, 60.0, 38, 18, 3),
         ("2026-11-25", 16.78, 6, 1, 1, 33.7, 28, 13, 2), ("2026-12-17", 25.37, 6, 2, 3, 49.8, 32, 8, 2)]


class Brown(unittest.TestCase):
    def test_by_hand(self):
        """492 touches, 150 drives, 52 potential assists over 632.9 possessions: 58.3, 17.8 and 6.2 (site: 7.0, 2.5, 0.5)."""
        import track_windows as TW
        pid = 1627759
        box = [dict(zip(("date", "min", "pts", "ast", "reb", "poss"), g)) for g in BROWN]
        blank = {src: 0 for m in ("Possessions", "Drives", "Passing") for src in TW.COUNTS[m].values() if isinstance(src, str)}
        days = [{**blank, "date": g[0], "player": "Jaylen Brown", "team": "PHI", "touches": g[6], "drives": g[7], "pot_ast": g[8]}
                for g in BROWN]
        w = TW.Windows({pid: box}, {pid: days}, None, None)
        for measure, col, n, per75 in (("Possessions", "TOUCHES", 492, 58.3), ("Drives", "DRIVES", 150, 17.8),
                                       ("Passing", "POTENTIAL_AST", 52, 6.2)):
            r = w.from_games(pid, 10, measure)
            self.assertEqual((r[col], r["GP"]), (n, 10))
            self.assertAlmostEqual(r["WCE_POSS"], 632.9, 1)
            self.assertEqual(round(r[col] / r["WCE_POSS"] * 75, 1), per75)


def docs(l10, gp=80, poss=600, n=60):
    """n players with a season of 60 touches per 75 and `l10` in the last ten."""
    ps = [dict(id=i, name=f"P{i}", m=dict(gmsc=dict(season=dict(v=10, n=gp)), pts={w: dict(v=20, n=640) for w in ("season", "l10")}))
          for i in range(n)]
    row = lambda v, k: [[v, k]]  # noqa: E731
    ext = dict(keys=["tch75"], players={str(i): dict(season=row(60.0, 1300), l10=row(l10, poss)) for i in range(n)})
    return dict(data={S: dict(players=ps)}), ext


class Gate(unittest.TestCase):
    def check(self, *a):
        import track_windows as TW
        return TW.check(*a, S)

    def test_quiet_when_right(self):
        self.assertEqual(self.check(*docs(55.0)), [])

    def test_a_crowd_far_from_its_season(self):
        self.assertIn("far from their season", self.check(*docs(7.0))[0])

    def test_possessions_of_other_games(self):
        self.assertIn("possessions are not those", " ".join(self.check(*docs(60.0, poss=130))))

    def test_eight_games_and_a_window_unlike_the_season(self):
        self.assertIn("last 10: 1 stat(s) differ", self.check(*docs(59.0, gp=8))[0])

    def test_the_refresh_alarms(self):
        import cloud_refresh as CR
        sv, ext = docs(7.0)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "savant-ext", "s"))
            json.dump(ext, open(os.path.join(d, "savant-ext", "s", f"{S}.json"), "w"))
            said = []
            CR.windows_gate(sv, S, d, said.append)
            self.assertEqual(len(said), 1)
            win = types.SimpleNamespace(summary=lambda: "", used={}, bundle={}, note="", off=["a row of 2 games for a window of 10"])
            CR.windows_gate(docs(55.0)[0], S, d + "/none", said.append, win)
            self.assertIn("a row of 2 games", said[1])
            CR.windows_gate({}, S, d, said.append)
            self.assertIn("the check failed", said[2])


if __name__ == "__main__":
    unittest.main()
