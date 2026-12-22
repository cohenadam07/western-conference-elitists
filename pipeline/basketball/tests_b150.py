"""B150: the Mac's game-by-game tracking was never published.

tracking_games.py nightly saves each game day's NBA.com tracking and hustle tables and checks the season
against NBA.com's season totals; the cloud publishes the Data Room's nba.tracking_games only when that
check passed. It never passed:
  - NBA.com's season tables count the newest game day hours after its day tables (Dec 19 2026, 11:05 ET:
    the passing table one game short for most players, 7,412 of 31,285 totals off);
  - NBA.com keeps correcting a game for days (half an hour later 80 totals were off, every one in a game
    from Dec 14 on, while all 31,016 through Dec 13 matched), and only the newest 3 game days were fetched
    again, so a correction older than that would have failed the check every night from then on;
  - a traded player can have one season row a team (Terance Mann, 12 games and 1), each compared with all
    of his days.
nightly now fetches the last week again every run and checks through the newest day. When that fails it
checks the newest settled day (older than the week); if that fails too it finds the first day off, fetches
it again and checks again, and otherwise tries each day of the week, newest first. It bundles through the
last day that checks out and names the days held back; the check adds a player's rows together and also
compares the players the season tables leave out.

These tests run nightly's fetch, check and bundle against a fake NBA.com (tracking_games.ask and
game_days), on a temporary folder of saved days.

    python3 pipeline/basketball/tests_b150.py
"""
import contextlib
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tracking_games as TG  # noqa: E402

SEASON = "2026-27"
TODAY = "2026-12-19"
DAYS = ["2026-12-05", "2026-12-08", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
WEEK = DAYS[2:]                   # the game days in the week before TODAY
SETTLED = DAYS[1]                 # the newest day older than all of them
PLAYERS = {1: ("Austin Reaves", "LAL"), 2: ("Jalen Green", "PHX"), 3: ("Terance Mann", "NOP")}
TABLE_OF = {(cls, (extra.get("pt_measure_type") or "")): name for name, _, cls, extra in TG.TABLES}


def cols(table):
    return sorted({src for t, src in TG.COLUMNS.values() if t == table and isinstance(src, str)})


def line(pid, day, table):
    """A player's own numbers for one day and table: whole numbers, different for every column."""
    base = pid * 7 + DAYS.index(day) * 3 + len(table)
    return {c: base + i for i, c in enumerate(cols(table))}


def mdy(d):
    return f"{d[5:7]}/{d[8:]}/{d[:4]}"


class NBA:
    """NBA.com as the fake sees it. truth[(day, pid, table)] = numbers; `lag`: days the season tables do not
    count yet; `season_extra[(day, pid, table)]`: what the season tables count for a game beyond its day
    table; `split`: players the season tables list once a team (his first day for the other team)."""

    def __init__(self, played, lag=()):
        self.played, self.lag, self.asked = played, set(lag), []
        self.truth = {(d, p, t): line(p, d, t) for d, ps in played.items() for p in ps for t, *_ in TG.TABLES}
        self.season_extra, self.split, self.unlisted = {}, set(), set()

    def bump(self, day, pid, table, col, by, season_only=False):
        target = self.season_extra if season_only else self.truth
        rec = dict(target.get((day, pid, table)) or {})
        rec[col] = rec.get(col, 0) + by
        target[(day, pid, table)] = rec

    def record(self, pid, nums, gp, team=None):
        name, own = PLAYERS[pid]
        return dict(PLAYER_ID=pid, PLAYER_NAME=name, TEAM_ABBREVIATION=team or own, GP=gp, **nums)

    def answer(self, recs):
        h = sorted({k for r in recs for k in r}) or ["PLAYER_ID"]
        return {"resultSets": [{"headers": h, "rowSet": [[r.get(k) for k in h] for r in recs]}]}

    def total(self, pid, table, ds):
        c = cols(table)
        return {k: sum(self.truth[(d, pid, table)][k] + (self.season_extra.get((d, pid, table)) or {}).get(k, 0)
                       for d in ds) for k in c}

    def ask(self, mod, cls, params):
        table = TABLE_OF[(cls, params.get("pt_measure_type") or "")]
        self.asked.append((table, params.get("date_from_nullable"), params.get("date_to_nullable")))
        if params.get("date_from_nullable"):       # one day
            day = next(d for d in DAYS if mdy(d) == params["date_from_nullable"])
            return self.answer([self.record(p, self.truth[(day, p, table)], 1) for p in self.played.get(day, ())])
        to = next(d for d in DAYS if mdy(d) == params["date_to_nullable"])
        recs = []
        for p in PLAYERS:
            ds = [d for d in DAYS if d <= to and d not in self.lag and p in self.played.get(d, ())]
            if not ds or p in self.unlisted:
                continue
            if p in self.split and len(ds) > 1:
                recs += [self.record(p, self.total(p, table, ds[:1]), 1, team="BKN"),
                         self.record(p, self.total(p, table, ds[1:]), len(ds) - 1)]
            else:
                recs.append(self.record(p, self.total(p, table, ds), len(ds)))
        return self.answer(recs)

    def cuts(self):
        """The days the season tables were asked through, in order, once each."""
        out = []
        for t, frm, to in self.asked:
            if frm is None and t == "drives":
                out.append(next(d for d in DAYS if mdy(d) == to))
        return out


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.root, self.out = os.path.join(self.d, "root"), os.path.join(self.d, "out")
        os.makedirs(os.path.join(self.root, SEASON))
        self.saved = (TG.ask, TG.game_days, TG.cmd_fetch)
        self.played = {d: [1, 2, 3] if i % 2 == 0 else [1, 3] for i, d in enumerate(DAYS)}
        self.logs = 0

    def tearDown(self):
        TG.ask, TG.game_days, TG.cmd_fetch = self.saved
        shutil.rmtree(self.d)

    def game_log(self, season):
        self.logs += 1
        return {d: 2 for d in DAYS}

    def save(self, nba, days=DAYS):
        """The days as the Mac saved them, from this NBA.com."""
        TG.ask = nba.ask
        for d in days:
            TG.fetch_day(self.root, SEASON, d)
        nba.asked.clear()

    def ns(self):
        return types.SimpleNamespace(root=self.root, season=SEASON, out=self.out, since=None, limit=None, today=TODAY)

    def run_nightly(self, nba):
        TG.ask, TG.game_days = nba.ask, self.game_log
        TG.cmd_fetch = lambda a: 0       # nightly's fetch is tested on its own: the days are saved already
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = TG.cmd_nightly(self.ns())
        doc = json.load(gzip.open(os.path.join(self.out, "games", f"{SEASON}.json.gz")))
        return rc, doc, out.getvalue()


class Nightly(Base):
    def test_a_season_that_adds_up_is_bundled_whole(self):
        nba = NBA(self.played)
        self.save(nba)
        rc, doc, _ = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["held"]), (0, True, DAYS[-1], []))
        self.assertEqual(sorted({r[0] for r in doc["rows"]}), DAYS)
        self.assertEqual(nba.cuts(), [DAYS[-1]])

    def test_the_newest_day_not_yet_in_the_season_tables_is_held_back(self):
        # Dec 19 2026, 11:05 ET: the season tables one game short for every man who played Dec 18
        nba = NBA(self.played, lag=[DAYS[-1]])
        self.save(nba)
        rc, doc, log = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["through"]), (0, True, DAYS[-2], DAYS[-2]))
        self.assertEqual(doc["check"]["held"], [DAYS[-1]])
        self.assertNotIn(DAYS[-1], {r[0] for r in doc["rows"]}, "a held day's rows went out")
        self.assertEqual(len(doc["rows"]), sum(len(self.played[d]) for d in DAYS[:-1]))
        self.assertIn(f"held back {DAYS[-1]}", log)
        self.assertEqual(nba.cuts(), [DAYS[-1], SETTLED, DAYS[-2]], "the newest, the settled day, then the week, newest first")

    def test_a_day_nba_com_corrected_after_it_was_saved(self):
        # Mikal Bridges: 7 drives saved for Dec 16, NBA.com's day and season tables say 8 half an hour later
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[4], 1, "drives", "DRIVES", 1)
        rc, doc, _ = self.run_nightly(nba)
        self.assertEqual((doc["check"]["ok"], doc["through"], doc["check"]["held"]), (True, DAYS[3], DAYS[4:]))

    def test_a_game_the_season_tables_count_differently_holds_back_the_week(self):
        # Austin Reaves: the Dec 14 table says 19 drives, the season tables count 21 for that game
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(WEEK[0], 1, "drives", "DRIVES", 2, season_only=True)
        rc, doc, log = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["held"]), (0, True, SETTLED, WEEK))
        self.assertEqual(nba.cuts(), [DAYS[-1], SETTLED] + WEEK[::-1][1:])
        self.assertEqual(sorted({r[0] for r in doc["rows"]}), DAYS[:2])

    def test_a_settled_day_off_fails_and_nothing_is_held_back(self):
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[0], 1, "drives", "DRIVES", 1, season_only=True)
        rc, doc, _ = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"]), (1, False))
        self.assertEqual(doc["check"]["through"], DAYS[-1], "the failure reported is the newest day's")
        self.assertGreater(doc["check"]["off"], 0)
        self.assertNotIn("held", doc["check"])
        self.assertEqual(doc["check"]["first_off"], DAYS[0])
        self.assertEqual((doc["check"]["settled"]["through"], doc["check"]["settled"]["ok"]), (SETTLED, False))
        # the newest, the settled day, the first day off found (NBA.com's day table for it is unchanged: no
        # recheck), and no day of the week: they could pass only by errors cancelling
        self.assertEqual(nba.cuts(), [DAYS[-1], SETTLED, DAYS[0]])

    def test_an_older_day_nba_com_corrected_is_fetched_again_the_same_night(self):
        # a correction more than a week after the game, in NBA.com's day table and its season totals
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[0], 2, "drives", "DRIVES", 1)
        rc, doc, log = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["held"]), (0, True, DAYS[-1], []))
        self.assertIn(f"{DAYS[0]}: the season totals through it no longer add up", log)
        self.assertEqual(TG.day_rows(self.root, SEASON, DAYS[0])[2]["drives"]["DRIVES"], line(2, DAYS[0], "drives")["DRIVES"] + 1)
        self.assertEqual(nba.cuts(), [DAYS[-1], SETTLED, DAYS[0], SETTLED, DAYS[-1]])
        through_first = [t for t, frm, to in nba.asked if frm is None and to == mdy(DAYS[0])]
        self.assertEqual(through_first, ["drives"], "the search asks only the tables that are off")

    def test_the_first_day_off_among_many(self):
        # Dec 30: the settled days are Dec 5, 8, 14 and 15; NBA.com corrected Dec 8 in both tables
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[1], 1, "drives", "DRIVES", 1)
        TG.ask, TG.game_days = nba.ask, self.game_log
        TG.cmd_fetch = lambda a: 0
        a = self.ns()
        a.today = "2026-12-30"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = TG.cmd_nightly(a)
        doc = json.load(gzip.open(os.path.join(self.out, "games", f"{SEASON}.json.gz")))
        self.assertEqual((rc, doc["check"]["ok"], doc["through"]), (0, True, DAYS[-1]))
        self.assertIn(f"{DAYS[1]}: the season totals through it no longer add up", out.getvalue())

    def test_two_older_days_corrected(self):
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[0], 1, "passing", "PASSES_MADE", 2)
        nba.bump(DAYS[1], 3, "drives", "DRIVES", 1)
        rc, doc, _ = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"]), (0, True, DAYS[-1]))

    def test_at_most_repairs_older_days_a_night(self):
        # REPAIRS 1, two older days corrected: one fetched again tonight (and the night fails), the other next night
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[0], 1, "drives", "DRIVES", 1)
        nba.bump(DAYS[1], 1, "drives", "DRIVES", 1)
        repairs, TG.REPAIRS = TG.REPAIRS, 1
        try:
            rc, doc, _ = self.run_nightly(nba)
            self.assertEqual((rc, doc["check"]["ok"], doc["check"]["first_off"]), (1, False, DAYS[0]))
            now = [TG.day_rows(self.root, SEASON, d)[1]["drives"]["DRIVES"] == nba.truth[(d, 1, "drives")]["DRIVES"] for d in DAYS[:2]]
            self.assertEqual(now, [True, False])
            rc, doc, _ = self.run_nightly(nba)
            self.assertEqual((rc, doc["check"]["ok"], doc["through"]), (0, True, DAYS[-1]), "the next night finishes the repair")
        finally:
            TG.REPAIRS = repairs

    def test_an_unsaved_newest_day_is_named_held(self):
        # its fetch failed: the days before it check out, and the result says it is not in the bundle
        nba = NBA(self.played)
        self.save(nba, DAYS[:-1])
        rc, doc, log = self.run_nightly(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["held"]), (0, True, DAYS[-2], [DAYS[-1]]))
        self.assertIn(f"not saved ({DAYS[-1]})", log)

    def test_a_held_day_comes_back_once_it_checks_out(self):
        nba = NBA(self.played, lag=[DAYS[-1]])
        self.save(nba)
        self.run_nightly(nba)
        nba.lag = set()
        rc, doc, _ = self.run_nightly(nba)
        self.assertEqual((rc, doc["through"], doc["check"]["held"]), (0, DAYS[-1], []))

    def test_one_game_log_a_run(self):
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(WEEK[0], 1, "drives", "DRIVES", 2, season_only=True)
        self.run_nightly(nba)
        self.assertEqual(self.logs, 1)

    def test_one_game_log_a_run_with_its_fetch(self):
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(WEEK[0], 1, "drives", "DRIVES", 2, season_only=True)
        TG.ask, TG.game_days = nba.ask, self.game_log
        with contextlib.redirect_stdout(io.StringIO()):
            rc = TG.cmd_nightly(self.ns())
        self.assertEqual((rc, self.logs), (0, 1))

    def test_nightly_uses_its_own_today_after_a_long_break(self):
        # Dec 30, no game since Dec 18: the newest three are the recent days, Dec 15 the settled one. A Dec 15
        # game the season tables count differently fails it: nothing is published (with the machine's clock,
        # Dec 19, Dec 14 would pass)
        nba = NBA(self.played)
        self.save(nba)
        nba.bump(DAYS[3], 1, "drives", "DRIVES", 2, season_only=True)
        TG.ask, TG.game_days = nba.ask, self.game_log
        TG.cmd_fetch = lambda a: 0
        a = self.ns()
        a.today = "2026-12-30"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = TG.cmd_nightly(a)
        doc = json.load(gzip.open(os.path.join(self.out, "games", f"{SEASON}.json.gz")))
        self.assertEqual((rc, doc["check"]["ok"], doc["check"]["through"], doc["check"]["first_off"]), (1, False, DAYS[-1], DAYS[3]))
        self.assertEqual(nba.cuts(), ["2026-12-18", "2026-12-15", "2026-12-08", "2026-12-14"])


class Fetch(Base):
    def fetched(self, today):
        nba = NBA(self.played)
        self.save(nba)
        TG.ask, TG.game_days = nba.ask, self.game_log
        a = self.ns()
        a.today = today
        with contextlib.redirect_stdout(io.StringIO()):
            rc = TG.cmd_fetch(a)
        return rc, sorted({next(d for d in DAYS if mdy(d) == frm) for t, frm, to in nba.asked if frm})

    def test_the_week_is_fetched_again(self):
        self.assertEqual(self.fetched(TODAY), (0, WEEK))

    def test_the_newest_three_are_fetched_again_after_a_long_break(self):
        self.assertEqual(self.fetched("2026-12-30"), (0, DAYS[-TG.REDO:]))

    def test_a_day_not_over_is_not_fetched(self):
        self.assertEqual(self.fetched(DAYS[-1]), (0, DAYS[2:-1]))

    def test_a_game_day_seven_days_back_is_still_in_the_week(self):
        self.assertEqual(self.fetched("2026-12-21"), (0, DAYS[2:]))

    def test_a_game_day_eight_days_back_is_not(self):
        self.assertEqual(self.fetched("2026-12-22"), (0, DAYS[3:]))

    def test_exactly_three_days_after_a_long_break(self):
        # the number itself, not TG.REDO
        self.assertEqual(self.fetched("2026-12-30"), (0, ["2026-12-16", "2026-12-17", "2026-12-18"]))

    def test_nothing_fetched_again_four_weeks_on(self):
        # the offseason: the last game days are settled
        self.assertEqual(self.fetched("2027-01-16"), (0, []))
        self.assertEqual(self.fetched("2027-01-15"), (0, ["2026-12-18"]))


class Check(Base):
    """cmd_check itself, through a given day."""

    def setUp(self):
        super().setUp()
        self.nba = NBA(self.played)
        self.save(self.nba)
        TG.game_days = self.game_log

    def check(self, through=None):
        a = self.ns()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = TG.cmd_check(a, through=through)
        return rc, a.result

    def test_through_a_day_sums_only_the_days_up_to_it(self):
        self.nba.lag = {DAYS[-1]}
        self.assertFalse(self.check()[1]["ok"])
        rc, res = self.check(DAYS[-2])
        self.assertEqual((rc, res["ok"], res["through"]), (0, True, DAYS[-2]))

    def test_the_season_tables_are_asked_through_that_day(self):
        self.check(DAYS[3])
        self.assertEqual(self.nba.cuts(), [DAYS[3]])
        self.assertTrue(all(to == mdy(DAYS[3]) for t, frm, to in self.nba.asked if frm is None))

    def test_a_traded_player_listed_once_a_team(self):
        # Terance Mann, Dec 19 2026: 12 games for one team and 1 for the other, then one row of 13
        self.nba.split = {3}
        rc, res = self.check()
        self.assertEqual((rc, res["ok"], res["off"]), (0, True, 0), res.get("examples"))

    def test_a_traded_players_rows_still_must_add_up(self):
        self.nba.split = {3}
        self.nba.bump(DAYS[0], 3, "drives", "DRIVES", 1, season_only=True)
        rc, res = self.check()
        self.assertEqual((rc, res["ok"], res["off"]), (1, False, 1), res.get("examples"))

    def test_a_player_the_season_tables_leave_out(self):
        # his saved days were never compared with anything (review, Dec 19)
        self.nba.unlisted = {2}
        rc, res = self.check()
        self.assertEqual((rc, res["ok"]), (1, False))
        self.assertIn("not in the season table", " ".join(res["examples"]))
        self.assertEqual(res["tables_off"], sorted(t for t, *_ in TG.TABLES))

    def test_a_part_of_the_check_never_passes(self):
        a = self.ns()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = TG.cmd_check(a, tables=["drives"])
        self.assertEqual((a.result["ok"], a.result["off"]), (False, 0))

    def test_no_saved_day_through_it(self):
        rc, res = self.check("2026-10-01")
        self.assertEqual((rc, res["ok"]), (1, False))

    def test_a_missing_day_says_so(self):
        os.remove(os.path.join(self.root, SEASON, DAYS[1], "done.json"))
        rc, res = self.check()
        self.assertEqual((rc, res["ok"]), (1, False))
        self.assertIn("not saved", res["why"])

    def test_a_missing_day_is_held_back_with_the_days_after_it(self):
        # nightly: a recent day not saved (its fetch failed) cannot be checked; the days before it can
        os.remove(os.path.join(self.root, SEASON, DAYS[4], "done.json"))
        TG.cmd_fetch = lambda a: 0
        with contextlib.redirect_stdout(io.StringIO()):
            rc = TG.cmd_nightly(self.ns())
        doc = json.load(gzip.open(os.path.join(self.out, "games", f"{SEASON}.json.gz")))
        self.assertEqual((rc, doc["through"], doc["check"]["held"]), (0, DAYS[3], DAYS[4:]))


class Bundle(Base):
    def test_a_failed_check_bundles_every_day(self):
        # as before B150: the cloud does not publish it; the rows are there to look at
        self.save(NBA({x: [1] for x in DAYS}))
        a = self.ns()
        a.result = {"ok": False, "through": DAYS[1]}
        with contextlib.redirect_stdout(io.StringIO()):
            TG.cmd_bundle(a)
        doc = json.load(gzip.open(os.path.join(self.out, "games", f"{SEASON}.json.gz")))
        self.assertEqual((doc["through"], len(doc["rows"])), (DAYS[-1], len(DAYS)))


if __name__ == "__main__":
    unittest.main(verbosity=1)
