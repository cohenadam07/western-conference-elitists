"""test_next.py: the morning rebuild of March odds, best games and the rest (next_refresh.py). The odds add up, the same inputs give the
same bytes, and the gate stops what it should and then writes nothing.

    python3 test_next.py        about a minute, committed files only; the rest of the season is made up here, nothing is written
"""
import copy
import datetime as dt
import os
import tempfile
import unittest

import numpy as np
import pandas as pd

import next_data as D
import next_march as M
import next_refresh as N

Y = D.year(D.NOW)
TODAY = dt.date(Y, 12, 29)                                       # the site's files are cut here, so the tests read the same all season
LOGS, GAMES = D.logs, D.games
D.logs = lambda s: LOGS(s)[lambda x: x.date < str(TODAY)] if s == D.NOW else LOGS(s)
D.games = lambda s: GAMES(s)[lambda x: x.date < str(TODAY)] if s == D.NOW else GAMES(s)


def rest():
    """A made-up rest of the season: every league plays a round robin from January 2."""
    by, out = {}, []
    for t, c in sorted(D.league(D.NOW).items()):
        by.setdefault(c, []).append(t)
    for c, ts in sorted(by.items()):
        ts = ts + [None] * (len(ts) % 2)
        for r in range(len(ts) - 1):
            for a, b in zip(ts[:len(ts) // 2], ts[::-1]):
                if a and b:
                    out.append(dict(gid=f"x{len(out)}", start=f"{dt.date(Y + 1, 1, 2) + dt.timedelta(3 * r)}T23:00Z", home=a, away=b, neutral=False, status="STATUS_SCHEDULED", conf=1, note=""))
            ts = [ts[0], ts[-1], *ts[1:-1]]
    return out


@unittest.skipIf(GAMES(D.NOW).date.max() < pd.Timestamp(Y, 12, 20), "the season has too few games yet")
class Morning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sched, cls.here = rest(), N.site(D.NOW) | {"season": D.NOW}
        cls.docs, cls.held = N.build(D.NOW, TODAY, cls.sched, sims=600)
        now, N.D.logs = D.logs, LOGS                              # a team's men are weighed against today's rating, so on today's games
        cls.docs["made"] = N.made(D.NOW, *N.roster(D.NOW))
        N.D.logs = now

    def bad(self, change, old=None, sched=None, today=TODAY):
        """The gate's reasons after a change to the new files, against the same files unchanged."""
        new = copy.deepcopy(self.docs)
        change(new)
        return N.gate(new, self.docs if old is None else old, self.here, self.sched if sched is None else sched, today)

    def stops(self, change, word, **k):
        why = self.bad(change, **k)
        self.assertTrue(any(word in w for w in why), f"wanted {word!r}, got {why}")

    def cell(self, col, f, row=0):
        def change(new):
            d = new["march"]
            i = d["cols"].index(col)
            d["rows"][row][i] = f(d["rows"][row][i])
        return change

    def test_a_good_morning_passes(self):
        self.assertEqual(self.bad(lambda n: None), [])
        self.assertEqual(self.bad(lambda n: None, old={}), [], "and so does a first one")
        self.assertIsNone(self.held)

    def test_same_inputs_same_bytes(self):
        games, _ = M.coming(self.sched, D.NOW, str(TODAY))
        self.assertEqual(D.pack(M.doc(D.NOW, str(TODAY), games, sims=600)), D.pack(self.docs["march"]))
        self.assertEqual(D.pack(N.twins(D.NOW, N.roster(D.NOW)[0])), D.pack(self.docs["twins"]))

    def test_odds_that_do_not_add_up(self):
        self.stops(self.cell("title", lambda v: v + 5), "title adds up")
        self.stops(self.cell("in", lambda v: 101), "outside 0 to 100")
        self.stops(self.cell("f4", lambda v: 99.9), "goes further")
        self.stops(self.cell("league_title", lambda v: v + 9, row=3), "league_title in league")
        self.stops(lambda n: n["march"]["rows"].pop(), "D1 teams")

    def test_a_record_or_wins_above_bubble_that_cannot_be(self):
        self.stops(self.cell("now_w", lambda v: v + 1), "records differ")
        self.stops(self.cell("wab", lambda v: 30), "wins above bubble")
        self.stops(self.cell("proj_w", lambda v: 1), "projected wins")

    def test_a_team_that_may_not_play(self):
        out = self.here["out"] | {self.docs["march"]["rows"][0][0]}
        self.assertTrue(any("may not play" in w for w in N.gate(self.docs, {}, dict(self.here, out=out), self.sched, TODAY)))

    def moved(self, col, by, games):
        """The first team below 40% has its odds moved, after this many new games."""
        old = copy.deepcopy(self.docs)
        d = old["march"]
        i = d["cols"].index(col)
        r = next(r for r in d["rows"] if r[i] < 40)
        r[i] += by
        old["march"]["through"] = str(TODAY - dt.timedelta(6))
        g = self.here["games"]
        g = pd.concat([g[g.date <= old["march"]["through"]], g.tail(games).assign(date=pd.Timestamp(TODAY), home=r[0], away="0")])
        return N.gate(self.docs, old, dict(self.here, games=g), self.sched, TODAY)

    def test_a_move_the_new_games_cannot_explain(self):
        self.assertTrue(any("in moved" in w for w in self.moved("in", 15, 0)))
        self.assertFalse(any("in moved" in w for w in self.moved("in", 15, 1)), "one game can do that")
        self.assertTrue(any("title moved" in w for w in self.moved("title", 12, 1)))

    def test_going_backwards_or_falling_behind(self):
        def back(n):
            for f in ("march", "best-games", "players"):
                n[f]["through"] = f"{Y}-12-01"
        self.stops(back, "the site's games go through")
        ahead = copy.deepcopy(self.docs)
        ahead["players"]["through"] = f"{Y}-12-31"
        self.stops(lambda n: None, "behind the", old=ahead)
        late = [dict(self.sched[i], gid=f"late{i}", start=f"{Y}-12-27T18:00Z") for i in range(6)]
        self.stops(lambda n: None, "stale", sched=self.sched + late)
        self.assertEqual(self.bad(lambda n: None, sched=self.sched + [dict(x, status="STATUS_POSTPONED") for x in late]), [])

    def test_men_who_drop_out(self):
        def cut(n):
            p = n["players"]["players"]
            n["players"]["players"] = dict(list(p.items())[:len(p) // 2])
            n["players"]["rated"] //= 2
        self.stops(cut, "men rated, down from")
        self.stops(cut, "men have start, down from")

        def fewer(n):
            n["translate"]["men"] = dict(list(n["translate"]["men"].items())[:100])
        self.stops(fewer, "translate: 100 men, down from")
        self.stops(lambda n: n["made"]["teams"].popitem(), "made:")
        self.stops(lambda n: next(iter(n["twins"]["teams"].values())).pop(), "twins:")

    def test_the_wrong_men(self):
        """Every man given another's numbers: each is in range, and all of them moved."""
        def swap(n):
            p = n["players"]["players"]
            n["players"]["players"] = dict(zip(p, np.random.default_rng(1).permutation(list(p.values()))))
        self.stops(swap, "nba moved")
        self.stops(swap, "next moved")
        self.stops(lambda n: n["players"]["players"].update(nobody={"nba": [1.0, .5]}), "not in this season's file")

    def test_chances_and_bands(self):
        def one(k, v):
            return lambda n: next(r for r in n["players"]["players"].values() if k in r).update({k: v})
        self.stops(one("nba", [10.0, 20.0]), "likelier to stick")
        self.stops(one("next", [9.0, 1.0, 5.0]), "outside its band")

    def test_best_games(self):
        self.stops(lambda n: n["best-games"]["season"].reverse(), "season is short, out of order")
        self.stops(lambda n: n["best-games"]["all"].pop(0) and n["best-games"]["all"].pop(0) and n["best-games"].update(all=n["best-games"]["all"][20:]), "best game on record")
        self.stops(lambda n: n["best-games"].update(scored=5), "down from")

    def test_a_failure_writes_nothing_and_a_pass_writes_all(self):
        real, sched = N.build, self.sched
        with tempfile.TemporaryDirectory() as t:
            N.build = lambda *a: (copy.deepcopy(self.docs), None)
            try:
                self.assertIn("6 files", N.run(D.NOW, TODAY, sched, t))
                was = {f: open(os.path.join(t, f), "rb").read() for f in sorted(os.listdir(t))}
                self.assertEqual(sorted(was), sorted(N.name(f, D.NOW) for f in self.docs))
                broken = copy.deepcopy(self.docs)
                broken["march"]["rows"][0][broken["march"]["cols"].index("title")] += 9
                N.build = lambda *a: (broken, None)
                with self.assertRaises(SystemExit) as e:
                    N.run(D.NOW, TODAY, sched, t)
                self.assertIn("nothing published", str(e.exception))
                self.assertEqual({f: open(os.path.join(t, f), "rb").read() for f in sorted(os.listdir(t))}, was)
            finally:
                N.build = real

    def test_league_tournaments(self):
        """Their games are not the season's: the first one on the schedule ends the odds, and none is played twice."""
        x = dict(self.sched[0], gid="t1", start=f"{Y + 1}-02-27T23:00Z", note="Atlantic Sun Championship - First Round")
        games, first = M.coming(self.sched + [x], D.NOW, str(TODAY))
        self.assertEqual((first, "t1" in set(games.gid)), (f"{Y + 1}-02-27", False))
        played = dict(x, gid=D.games(D.NOW).gid.iloc[-1])
        games, first = M.coming(self.sched + [played], D.NOW, str(TODAY))
        self.assertEqual((first, played["gid"] in set(games.gid)), (f"{Y + 1}-02-27", False), "still held once the site has it")
        real, N.M.doc = N.M.doc, lambda *a, **k: {"through": "x"}
        try:
            self.assertIn("march", N.build(D.NOW, dt.date(Y + 1, 2, 26), self.sched + [x])[0])
            new, held = N.build(D.NOW, dt.date(Y + 1, 2, 27), self.sched + [x])
            self.assertNotIn("march", new)
            self.assertIn("held", held)
            self.assertIn("march", N.build(D.NOW, dt.date(Y + 1, 2, 28), self.sched)[0])
            self.assertNotIn("march", N.build(D.NOW, dt.date(Y + 1, 3, 1), self.sched)[0], "and by March 1 whatever the schedule says")
        finally:
            N.M.doc = real

    def test_the_schedule_as_espn_sends_it(self):
        import espn_cbb as E
        c = dict(id="9", date=f"{Y + 1}-01-05T00:00Z", competitions=[dict(neutralSite=True, conferenceCompetition=True, notes=[dict(headline="A Classic")], status=dict(type=dict(name="STATUS_SCHEDULED")),
                 competitors=[dict(homeAway="home", team=dict(id=150)), dict(homeAway="away", team=dict(id=153))])])
        real, days = E.scoreboard, []
        E.scoreboard = lambda d: days.append(d) or dict(events=[c] if len(days) == 1 else [])
        try:
            got = N.schedule(D.NOW, dt.date(Y + 1, 1, 4), TODAY)
            self.assertEqual((len(got), got[0]["home"], got[0]["conf"], got[0]["note"], days[-1]), (1, "150", 1, "A Classic", dt.date(Y + 1, 3, 16)))
            games, _ = M.coming(got, D.NOW, str(TODAY))
            self.assertEqual((str(games.date.iloc[0].date()), int(games.neutral.iloc[0])), (f"{Y + 1}-01-04", 1), "its Eastern date")
            E.scoreboard = lambda d: None
            with self.assertRaises(SystemExit):
                N.schedule(D.NOW, dt.date(Y + 1, 1, 4), TODAY)
        finally:
            E.scoreboard = real


class Quiet(unittest.TestCase):
    def test_out_of_season_it_does_nothing(self):
        for d in (dt.date(Y, 11, 20), dt.date(Y + 1, 4, 20)):
            self.assertIn("waits", N.run(D.NOW, d, [], "/nowhere"))


if __name__ == "__main__":
    unittest.main()
