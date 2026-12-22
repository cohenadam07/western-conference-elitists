"""B423 (Dec 2026): 2019-20's play-by-play stats left out the 88 seeding games of July 30 to August 14 2020.

espn_history.main() stopped every season at June 30, whatever the calendar beside it said, so LeBron James had 60 games
and Damian Lillard 58. A finished season now runs to the last regular-season game on our own list (public/bcs/data/games,
the site's nba.games), and the seed must have each man in as many games as his card says he played.

    python3 pipeline/basketball/tests_b423.py
"""
import contextlib
import datetime as dt
import gzip
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]

import espn_history as H  # noqa: E402
import espn_source as S  # noqa: E402

SEASONS = [f"{y}-{str(y + 1)[2:]}" for y in range(2002, 2026)]


def games(season):
    """{game: (date, type)} from our own list, played games only."""
    d = json.load(gzip.open(os.path.join(H.PUBLIC, "bcs", "data", "games", f"{season}.json.gz")))
    c = d["columns"].index
    return {r[c("gid")] or r[c("nba_gid")]: (r[c("date")], r[c("type")]) for r in d["rows"] if (r[c("pts")] or 0) > 0}


def seed(season):
    return json.load(open(os.path.join(HERE, "seed", "ext-pbp", f"{season}.json")))


class Calendar(unittest.TestCase):
    def test_the_seasons_that_ran_late(self):
        self.assertEqual(S.season_dates("2019-20")[1], dt.date(2020, 8, 14))      # the play-in game was Aug 15
        self.assertEqual(S.season_dates("2020-21")[1], dt.date(2021, 5, 16))
        self.assertEqual(S.season_dates("2011-12")[1], dt.date(2012, 4, 26))

    def test_every_finished_season_holds_all_its_games_and_no_others(self):
        want = {s: 1230 for s in SEASONS} | {"2002-03": 1189, "2003-04": 1189, "2011-12": 990, "2012-13": 1229, "2019-20": 1059, "2020-21": 1080}
        for s in SEASONS:
            a, b = (d.isoformat() for d in S.season_dates(s))
            inside = [k for d, k in games(s).values() if a <= d <= b]
            self.assertEqual((s, len(inside), set(inside)), (s, want[s], {"RS"}))

    def test_a_season_with_no_playoff_game_yet_keeps_the_plain_calendar(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "bcs", "data", "games"))
            with gzip.open(os.path.join(d, "bcs", "data", "games", "2026-27.json.gz"), "wt") as fh:
                json.dump({"columns": ["date", "type"], "rows": [["2026-12-01", "RS"]]}, fh)      # made up
            with mock.patch.object(H, "PUBLIC", d):
                self.assertEqual(S.season_dates("2026-27")[1], dt.date(2027, 4, 30))
                self.assertEqual(S.season_dates("2027-28")[1], dt.date(2028, 4, 30))              # no list at all


class TheLoop(unittest.TestCase):
    """main() asks ESPN for every day to August 14 2020, and takes neither the play-in nor the playoffs."""

    def test_main_reaches_the_seeding_games(self):
        asked, took = set(), []

        def board(day):
            asked.add(day)
            kind = 5 if day == dt.date(2020, 8, 15) else 3 if day > dt.date(2020, 8, 15) else 2
            return {"events": [{"id": day.isoformat(), "season": {"type": kind}, "status": {"type": {"name": "STATUS_FINAL"}}}]}

        real = S.season_events

        def fetch(season, cache_dir, through=None, **_):
            took.extend(d for _, d, _, kind in real(season, through=through) if kind in (2, None))
            return []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(S, "scoreboard", board), mock.patch.object(S, "fetch_season", fetch), \
             mock.patch.object(sys, "argv", ["espn_history.py", d, d, "2019-20", "2019-20"]), contextlib.redirect_stdout(io.StringIO()):
            H.main()
        self.assertEqual(max(took)[:10], "2020-08-14")
        self.assertEqual(max(asked), dt.date(2020, 8, 14))


class TheSeed(unittest.TestCase):
    def test_the_bubble_is_counted(self):
        s = seed("2019-20")
        self.assertEqual({n: s[i]["gp"] for n, i in (("LeBron James", "2544"), ("Damian Lillard", "203081"), ("Devin Booker", "1626164"),
                                                     ("T.J. Warren", "203933"), ("James Harden", "201935"))},
                         {"LeBron James": 67, "Damian Lillard": 66, "Devin Booker": 70, "T.J. Warren": 67, "James Harden": 68})

    def test_as_many_games_as_the_card(self):
        """Games in the plays against the NBA's games played (savant-ext's startp sample), 40 games or more, from 2008-09
        (before it ESPN lacks the plays of more games, B406): within a game for 99% of the men. 2019-20 had 98 of 315."""
        for s in SEASONS:
            if s < "2008-09":
                continue
            d = json.load(open(os.path.join(H.PUBLIC, "savant-ext", "s", f"{s}.json")))
            i, got = d["keys"].index("startp"), seed(s)
            card = {k: p["season"][i][1] for k, p in d["players"].items() if p.get("season") and p["season"][i] and p["season"][i][1]}
            men = [k for k, n in card.items() if n >= 40]
            near = sum(abs(got.get(k, {}).get("gp", 0) - card[k]) <= 1 for k in men)
            self.assertGreater(len(men), 200, s)
            self.assertGreaterEqual(near / len(men), 0.99, f"{s}: {near} of {len(men)}")


if __name__ == "__main__":
    unittest.main()
