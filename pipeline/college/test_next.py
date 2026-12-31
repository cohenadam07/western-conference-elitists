"""test_next.py: the morning rebuild of March odds, wins needed, best games and the rest (next_refresh.py). The odds add up, the same inputs give the
same bytes, and the gate stops what it should and then writes nothing.

    python3 test_next.py        two to three minutes, committed files only; the rest of the season is made up here, nothing is written
"""
import copy
import datetime as dt
import functools
import json
import os
import tempfile
import unittest
from unittest import mock

import next_data as D                       # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

import next_march as M
import next_refresh as N
import next_lead as L
import next_matchups as X
import next_wild as W

Y = D.year(D.NOW)
TODAY = dt.date(Y, 12, 29)                                       # the site's files are cut here, so the tests read the same all season
LOGS, GAMES, FRAME = D.logs, D.games, D.frame
D.logs = lambda s: LOGS(s)[lambda x: x.date < str(TODAY)] if s == D.NOW else LOGS(s)
D.games = lambda s: GAMES(s)[lambda x: x.date < str(TODAY)] if s == D.NOW else GAMES(s)
D.frame = lambda *p: FRAME(*p)[lambda x: x.date < str(TODAY)] if p == ("cbb", "games", D.NOW) else FRAME(*p)      # wins over teams outside D1 are read here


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
        cls.docs["portal"] = dict(N.K.docs(D.NOW, D.logs(D.NOW).date.max().date().isoformat())["portal"], through=cls.here["through"])
        N.D.logs = now

    @staticmethod
    @functools.lru_cache(None)
    def model():
        """The Predictions tab's own model on the games before TODAY, built once: half a minute each time."""
        gm, lg = D.F.games(D.NOW), D.F.logs(D.NOW)
        return M.PR.Model(D.NOW, TODAY, S=D.F.Season(D.NOW, gm=gm[gm.date < str(TODAY)].reset_index(drop=True), lg=lg[lg.date < str(TODAY)].reset_index(drop=True)))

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
        day = self.here["through"]
        again = M.docs(D.NOW, str(TODAY), games, sims=600) | {"risers": N.K.docs(D.NOW, day)["risers"]} | N.S.docs(D.NOW, day) | N.R.docs(D.NOW, day)
        self.assertEqual({k: D.pack(v) for k, v in again.items()}, {k: D.pack(self.docs[k]) for k in again})
        self.assertEqual(set(again), {"march", "wins", "big-games", "risers", "shooters", "roster"})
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

    def test_a_conference_race_that_does_not_add_up(self):
        self.stops(self.cell("league_w", lambda v: v + 3), "not half its games")
        self.stops(self.cell("league_w", lambda v: 40), "do not fit its league games")
        self.stops(self.cell("league_now_w", lambda v: v + 1), "not half its games")
        race = lambda n: next(iter(n["big-games"]["races"].values()))      # noqa: E731
        at = self.docs["big-games"]["cols"].index
        self.stops(lambda n: race(n).reverse(), "the race in league")
        self.stops(lambda n: race(n)[0].__setitem__(at("h_win"), 0.0), "the race in league")
        self.stops(lambda n: race(n)[0].__setitem__(at("gid"), "1"), "the race in league")
        self.stops(lambda n: n["big-games"]["races"].update({"1": n["big-games"]["races"]["2"]}), "the race in league 1")

    def test_league_wins_by_hand(self):
        """Four teams, all but one game played: 3-0, 1-1, 1-1 and 0-3 before it, and the last game is a sure thing."""
        ids, day = ["1", "2", "3", "4"], pd.Timestamp(Y, 12, 1)
        g = [("1", "2", 9), ("1", "3", 9), ("1", "4", 9), ("2", "4", 9), ("3", "4", 9)]
        played = pd.DataFrame([dict(gid=f"g{i}", date=day, home=h, away=a, neutral=0, m=m, conf_game=1, hc="x", ac="x") for i, (h, a, m) in enumerate(g)])
        sched = pd.DataFrame([dict(gid="last", date=pd.Timestamp(Y + 1, 1, 2), home="2", away="3", neutral=1, c=True, mu=900.)])
        cf = {t: "x" for t in ids} | {f"y{i}": f"y{i % 8}" for i in range(80)}                    # and eight leagues that never play, to fill the field
        o, *_ = M.simulate(str(TODAY), dict.fromkeys(cf, 0.), played, sched, cf, {c: (None, {}, 0) for c in cf.values()}, D.frozen("march")["P"], sims=40, nat=M.FIELD - 9)
        self.assertEqual([(int(r.lw), int(r.ll), int(r.lg), r.cw, r.cfin) for r in o.loc[ids].itertuples()], [(3, 0, 3, 3., 1.), (1, 1, 3, 2., 2.), (1, 1, 3, 1., 3.), (0, 3, 3, 0., 4.)])

    def test_a_man_who_missed_one_game_is_not_out_until_april(self):
        """The same two teams on the same floor, five days, two weeks and two months away: the points for men who sat out the last game count in full, by half, and not at all."""
        self.assertEqual(M.still_out([-1, 0, 6, 7, 20, 21, 70]).tolist(), [1., 1., 1., .5, .5, 0., 0.])
        m = self.model()
        out = pd.Series({t: m.S.lineups.of(t, str(TODAY))[2] for t in sorted(D.league(D.NOW))}) * m.L["w"]["sat_out"]
        short, full = out.idxmin(), out.idxmax()
        self.assertLess(out[short], out[full] - 1, "a team far short last time, and one that was not")
        g = pd.DataFrame([dict(gid=str(i), start=f"{TODAY + dt.timedelta(d)}T23:00Z", date=pd.Timestamp(TODAY + dt.timedelta(d)), home=short, away=full, neutral=0) for i, d in enumerate((5, 14, 60))])
        def season(s, gm, lg):                      # the season and the model known() would build are the ones model() has: checked, not built again
            self.assertEqual((s, len(gm), len(lg)), (D.NOW, sum(D.F.games(D.NOW).date < str(TODAY)), sum(D.F.logs(D.NOW).date < str(TODAY))))
            return m.S
        with mock.patch.object(M.F, "Season", season), mock.patch.object(M.PR, "Model", lambda s, d, S: m if (s, d, S) == (D.NOW, TODAY, m.S) else None):
            st, x = M.known(D.NOW, str(TODAY), g)
        near, mid, far = x.mu
        self.assertAlmostEqual(far - near, out[full] - out[short], delta=.11)                       # the margins are rounded to a tenth first
        self.assertAlmostEqual(mid - near, (out[full] - out[short]) / 2, delta=.11)
        d = self.docs["march"]
        pts = {r[0]: r[d["cols"].index("pts")] for r in d["rows"]}
        self.assertEqual({t: round(st[t], 1) for t in pts}, pts)
        self.stops(self.cell("pts", lambda v: None), "without its strength")

    def test_big_wins_count_with_the_committee(self):
        """Every game played, and a committee that looks at nothing but the best wins: the field is the teams with the most of them, counted here one game at a time."""
        g = D.games(D.NOW)
        g = g[g.postseason == 0]
        cf, (R, _) = D.league(D.NOW), M.rating(g, sorted(set(g.home) | set(g.away)))
        rank = {t: i + 1 for i, t in enumerate(R.sort_values(ascending=False).index)}
        for k, (home, neutral, away) in (("q1", (30, 50, 75)), ("q12", (75, 100, 135))):
            best = dict.fromkeys(set(cf) & set(rank), 0)
            for h, a, m, n in zip(g.home, g.away, g.m, g.neutral):
                w, l, most = (h, a, neutral if n else home) if m > 0 else (a, h, neutral if n else away)
                best[w] += rank[l] <= most
            like = dict(wab=0., R=0., q1=0., q12=0.) | {k: 1000.}
            P = D.frozen("march")["P"] | dict(sel=like, seed={i: -v for i, v in like.items()} | dict(sd=.01))
            none = pd.DataFrame(dict(gid=[], date=pd.to_datetime([]), home=[], away=[], neutral=[], c=[], mu=[]))
            o, *_ = M.simulate(str(TODAY), dict.fromkeys(best, 0.), g, none, {t: cf[t] for t in best}, {}, P, sims=8, nat=64, pairs=(0, 0))
            cut = sorted(best.values())[-64]
            self.assertGreater(cut, 0)
            self.assertEqual({(best[t] > cut, o.inn[t]) for t in best if best[t] != cut}, {(True, 1.), (False, 0.)}, k)

    def test_what_the_page_says_of_the_odds_is_about_this_simulator(self):
        """The page once quoted a race test run on the simulator before this one."""
        with open(os.path.join(D.HERE, "..", "..", "research", "cbb-next", "march", "quotes.json")) as f:
            self.assertEqual(json.load(f)["model"], M.fingerprint(), "the simulator changed: test it on past seasons again (research/cbb-next/march/quotes.py), then correct the page")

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
            for f in ("march", "wins", "best-games", "players", "risers"):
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
        self.stops(lambda n: next(iter(n["twins"]["teams"].values())).reverse(), "the nearest is not first")
        self.stops(lambda n: next(iter(n["made"]["teams"].values())).__setitem__(-2, 60.0), "their total do not agree")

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

    def test_the_translator_speaks_for_its_date(self):
        """It once put a December line, and league ratings that run hot in December, through numbers learned on whole seasons."""
        T, R, cuts = self.docs["translate"], self.docs["roster"], D.frozen("translate")["cuts"]
        self.assertEqual([(round(w, 4), cuts[c]) for c, w in N.P.between(D.NOW, self.here["through"])], [tuple(p) for p in T["parts"]])
        self.assertNotEqual(cuts["12-23"], cuts["end"])
        for c, i in {c: t for t, c in D.league(D.NOW).items()}.items():
            self.assertAlmostEqual(T["leagues"][c], R["teams"][i]["c"], delta=.051)
        for i, m in list(T["men"].items())[:300]:
            self.assertAlmostEqual(m[4], R["teams"][R["men"][i][0]]["p"], delta=.006)
        self.stops(lambda n: n["translate"]["parts"][0].__setitem__(0, .5), "its weights do not add up")

    def test_wins_needed(self):
        i, v = next((i, v) for i, v in self.docs["wins"]["teams"].items() if v["n50"] and v["n50"] > v["lo"])

        def one(**k):
            return lambda n: n["wins"]["teams"][i].update(k)
        self.stops(one(**{"in": v["in"] + 3}), "not the ones on March odds")
        self.stops(one(pct=v["pct"][::-1]), "do not rise with its wins")
        self.stops(one(n50=v["n50"] - 1), "lines do not fit")
        self.stops(one(p50=None), "lines do not fit")
        self.stops(one(nd1=v["nd1"] + 1), "differ from the box scores")
        self.stops(lambda n: n["wins"].update(runs=1), "not from the runs")
        self.stops(lambda n: n.pop("wins"), "come from the same runs")

    def test_big_games(self):
        at = self.docs["big-games"]["cols"].index

        def one(c, f, k="field"):
            return lambda n: n["big-games"][k][0].__setitem__(at(c), f(n["big-games"][k][0][at(c)]))
        self.stops(one("h_win", lambda v: min(v + 9, 100) if v < 91 else v - 9), "do not average")
        self.stops(one("a_now", lambda v: v + 1, "league"), "league odds are not the ones")
        self.stops(one("date", lambda v: f"{Y + 1}-02-01"), "not this week's")
        self.stops(one("gid", lambda v: "gone"), "not this week's")
        self.stops(lambda n: n["big-games"]["league"].reverse(), "league is out of order")
        self.stops(lambda n: next(v for v in n["big-games"]["teams"].values() if v)[0].__setitem__(5, 0.0), "own list")
        self.stops(lambda n: None, "the week is", today=TODAY + dt.timedelta(1))

    def test_one_chance_a_game(self):
        """Biggest games and the Predictions tab name the same game: one chance."""
        b = self.docs["big-games"]
        r = dict(zip(b["cols"], b["field"][0]))
        say = lambda by, day: N.gate(self.docs, {}, dict(self.here, said=dict(through=day, win={r["gid"]: r["home_win"] + by})), self.sched, TODAY)     # noqa: E731
        self.assertEqual(say(.4, b["through"]), [])
        self.assertTrue(any("another chance than on the Predictions tab" in w for w in say(10, b["through"])))
        self.assertEqual(say(10, f"{Y}-12-01"), [], "one of the two is a night behind")

    def test_odds_and_predictions_are_one_model(self):
        """The odds are run on the Predictions tab's own chance for every game."""
        games, _ = M.coming(self.sched, D.NOW, str(TODAY))
        said = self.model().predict(games.assign(gid=games.gid.astype(str)).to_dict("records"))
        b = self.docs["big-games"]
        rows = [dict(zip(b["cols"], r)) for k in ("field", "league") for r in b[k]]
        self.assertGreater(len(rows), 10)
        off = np.abs([r["home_win"] - said[r["gid"]]["w"] for r in rows])       # 600 runs: a coin flip is off by 1.6 points on average, 2.0 its standard error
        self.assertLess(off.mean(), 2.2)
        self.assertLess(off.max(), 8.2)

    def test_one_game_by_hand(self):
        """Two teams, one game, no ties to anyone: the swing is the whole difference between winning and losing it."""
        o = pd.DataFrame(dict(inn=[.5, .3], cfirst=[0., 0.]), index=["a", "b"])
        g = pd.DataFrame(dict(gid=["1"], date=[pd.Timestamp(TODAY)], home=["a"], away=["b"], neutral=[0], c=[False]))
        b = M.big_games({}, str(TODAY), o, dict(games=g, home=np.array([.6]), won=dict(inn=np.array([[.45, .2]]), cfirst=np.zeros((1, 2)))), 1000, dict(a="x", b="y"))
        # home: 45 of its 60 wins get in and 5 of its 40 losses; away: 20 of its 40 wins and 10 of its 60 losses. .48 x (62.5 + 33.3) = 46
        self.assertEqual(b["field"], [["1", str(TODAY), "a", "b", 0, 60.0, 50.0, 75.0, 12.5, 30.0, 50.0, 16.7, 46.0]])
        self.assertEqual(b["teams"]["b"], [["1", str(TODAY), "a", -1, 40.0, 50.0, 16.7, 16.0]])
        self.assertEqual(b["races"], {}, "no league game, no race")
        # the same numbers for first place in their league, two months away: not this week's, but on the league's own list
        late, o["cfirst"] = pd.Timestamp(Y + 1, 2, 20), [.5, .3]
        b = M.big_games({}, str(TODAY), o, dict(games=g.assign(c=True, date=late), home=np.array([.6]), won=dict(inn=np.zeros((1, 2)), cfirst=np.array([[.45, .2]]))), 1000, dict(a="x", b="x"))
        self.assertEqual((b["league"], b["races"]), ([], {"x": [["1", str(late.date()), "a", "b", 0, 60.0, 50.0, 75.0, 12.5, 30.0, 50.0, 16.7, 46.0]]}))

    def test_risers(self):
        def one(k, c, f):
            return lambda n: n["risers"][k]["players"][0].__setitem__(n["risers"][k]["cols"].index(c), f(n["risers"][k]["players"][0][n["risers"][k]["cols"].index(c)]))
        self.stops(one("fresh", "id", lambda v: "nobody"), "risers: a man")
        self.stops(one("fresh", "savant_value", lambda v: -50.0), "freshmen are out of order")
        self.stops(one("improved", "rating_expected", lambda v: v + 1), "not his pace less")
        self.stops(one("improved", "minutes_pct", lambda v: 12.0), "hardly play")
        self.stops(one("improved", "page_now", lambda v: v + .2), "not the one on his page")
        self.stops(lambda n: n["risers"]["improved"].update(of=300), "men in improved, down from")
        # the gain shown is cooled: in December the top 25 used to say 4.6 and finish at 3.7
        c, k = D.frozen("classes"), {x: i for i, x in enumerate(self.docs["risers"]["improved"]["cols"])}
        rate, _ = N.K.paces(D.NOW, self.here["through"], pd.Series(dtype=float))
        a, b = (sum(w * c["cuts"][x]["gain"][j] for x, w in N.P.between(D.NOW, self.here["through"])) for j in (0, 1))
        for r in self.docs["risers"]["improved"]["players"]:
            self.assertAlmostEqual(r[k["gain_over_expected"]], a + b * (rate[r[0]] - r[k["rating_expected"]]), delta=.11)
        for x, v in c["cuts"].items():
            self.assertLess(abs(c["checks"][x]["improved_said"] - c["checks"][x]["improved_was"]), .15, x)
        self.assertLess(c["cuts"]["12-23"]["gain"][1], .85)

        def shuffled(n):
            for r in n["risers"]["fresh"]["players"]:
                r[7] = -(r[7] or 0)
        self.stops(shuffled, "fresh paces moved")

    def test_portal(self):
        t = next(t for t, v in self.docs["portal"]["teams"].items() if len(v.get("men", [])) > 3)
        self.stops(lambda n: n["portal"]["teams"][t]["men"].pop(0), "men do not add up")
        self.stops(lambda n: n["portal"]["teams"][t]["men"][0].__setitem__(8, 40.0), "men do not add up")
        self.stops(lambda n: n["portal"]["teams"][t]["in"].update(gain=30.0), "men do not add up")
        self.stops(lambda n: n["portal"]["teams"][t]["in"].update(n=50), "came and the men who left")

        def faster(n):
            for v in n["portal"]["teams"].values():
                for s in ("in", "out"):
                    if s in v:
                        v[s].update(pace=v[s]["pace"] + 2, gain=v[s]["gain"] + 2)
        self.stops(faster, "average school's pace moved")
        self.stops(lambda n: n["made"]["teams"][t][-1][-1].__setitem__(-1, 40.0) or [m.__setitem__(1, m[1] + .2) for m in n["made"]["teams"][t][-1]], "add other points than on their team's page")

    def test_everyone_on_a_team_is_counted_once(self):
        cols = self.docs["made"]["cols"]
        at = cols.index("new_tr")
        t = next(t for t, r in self.docs["made"]["teams"].items() if r[at])
        self.stops(lambda n: n["made"]["teams"][t].__setitem__(at, n["made"]["teams"][t][at] + 5), "are not all its minutes")

    def test_shooters(self):
        at = self.docs["shooters"]["cols"].index

        def one(c, f, row=0):
            return lambda n: n["shooters"]["players"][row].__setitem__(at(c), f(n["shooters"]["players"][row][at(c)]))

        def every(c, by):
            def change(n):
                for r in n["shooters"]["players"]:
                    r[at(c)] = None if r[at(c)] is None else round(r[at(c)] + by, 1)
            return change
        self.stops(one("three_made", lambda v: v + 1), "three makes and tries differ")
        self.stops(one("ft_tries", lambda v: v + 1), "ft makes and tries differ")
        self.stops(one("three_real", lambda v: None), "none on enough")
        self.stops(one("three_low", lambda v: 60.0), "outside its own")
        self.stops(one("id", lambda v: "nobody"), "not in this season's file")
        self.stops(lambda n: n["shooters"]["players"].reverse(), "out of order")
        self.stops(lambda n: n["shooters"].update(players=n["shooters"]["players"][:2000]), "men, down from")
        self.stops(lambda n: n["shooters"]["league"].update(threes=52), "country's percentages")
        for c, by in (("three", .8), ("ft", 2)):
            def change(n):
                for k in ("real", "low", "high"):
                    every(f"{c}_{k}", by)(n)                                    # noqa: B023
            self.stops(change, f"{c} percentages moved")

    def test_real_shooting_by_hand(self):
        """Four men's threes added up from their game lines: this season's, .83 of last season's, .65 of the two before, and 567 tries as a man like him."""
        doc, w = self.docs["shooters"], D.frozen("shooters")["threes"]
        self.assertEqual([round(w[k], 2) for k in ("last", "older")] + [round(w["usual_tries"])], [.83, .65, 567])
        rows, who = {r[0]: dict(zip(doc["cols"], r)) for r in doc["players"]}, D.players(D.NOW).set_index("name").id
        d1 = lambda s: D.logs(s)[lambda x: x.non_d1 == 0]                      # noqa: E731
        now = d1(D.NOW)
        now = now.fg3m.sum() / now.fg3a.sum()
        for name in ("Paul McNeil Jr.", "Tyler Lundblade", "Dallin Hall", "Bruce Branch III"):
            i = who[name]
            r = rows[i]
            m, n = r["three_made"] + w["usual_tries"] * r["three_usual_for_him"] / 100, r["three_tries"] + w["usual_tries"]
            for back, k in ((1, w["last"]), (2, w["older"]), (3, w["older"])):
                g = d1(f"{Y - back}-{str(Y - back + 1)[2:]}")
                his, all3 = g[g.player_id == i], g.fg3m.sum() / g.fg3a.sum()
                m, n = m + k * (his.fg3m.sum() + his.fg3a.sum() * (now - all3)), n + k * his.fg3a.sum()
            self.assertAlmostEqual(100 * m / n, r["three_real"], delta=.11, msg=name)

    def test_a_roster_by_hand(self):
        """Ten men with the same minutes score play 20 minutes each, half a share."""
        men = {str(i): ["a", "So", 2.0 if i < 5 else 0.0, 0.0, 0, 0, 0, 0] for i in range(9)}
        men["new"] = ["b", "Jr", 9.0, 5.0, 1.0, 2.0, 0.0, 0.0]                 # his numbers for staying are not used
        d = dict(teams=dict(a=dict(p=10, c=2, b=1.0)), men=men, conf=[.5, 0.0], fill=dict(n=10, r=[0, 0, 0, 0], z=[0, 0, 0, 0]), cap=.95, b=1)
        # he brings 1 + 2 x 1 + .5 x .2 = 3.1. The rest 10. 1 + .5 x 13.1 = 7.55
        self.assertAlmostEqual(N.R.project(d, "a", men), 7.55, places=6)
        back = [m for m in men if m != "new"]
        self.assertAlmostEqual(N.R.project(d, "a", back), 6.0, places=6, msg="an open spot worth nothing")
        # a team at 12 in a league at 2: 1 + .1 x 12 + .2 x 2 + .3 x (12 - 10) = 3.2, half a share of it
        self.assertAlmostEqual(N.R.project(dict(d, teams=dict(a=dict(p=12, c=2, b=1.0)), fill=dict(n=10, r=[1, .1, .2, .3], z=[0, 0, 0, 0])), "a", back), 7.6, places=6, msg="an open spot by the team and its league")

    def test_one_forecast_a_man(self):
        """His page and the roster builder once had two models and two answers: 8.5 on one and 11.3 on the other for the same freshman. Now it is their average, in both places."""
        men, a, got = self.docs["roster"]["men"], N.P.men(D.NOW, self.here["through"]), self.docs["players"]["players"]
        r = np.array([(men[i][2], v["next"][0], a.next[i]) for i, v in got.items() if "next" in v]).astype(float)
        self.assertGreater(len(r), 2000)
        self.assertLessEqual(np.abs(r[:, 0] - r[:, 1]).max(), .0502)
        self.assertGreater(np.corrcoef(r[:, 0], r[:, 2])[0, 1], .95)
        self.stops(lambda n: next(v for v in n["players"]["players"].values() if "next" in v)["next"].__setitem__(0, 24.9), "another rating for next season than on their own page")

    def test_the_builder_never_scales_a_man(self):
        """A multiplier on the men (1.15 in December) made team totals fit and oversold every single man by as much."""
        for c, m in D.frozen("roster")["cuts"].items():
            self.assertEqual(m["bt"][1], 1, c)
            a, b, lo, hi = m["change"]
            self.assertTrue(a > 0 and b > 0 and lo < 0 < hi, c)
            self.assertGreater(m["range"][10][1] - m["range"][10][0], m["range"][0][1] - m["range"][0][0], "more open spots, a wider range")
        pros, a = self.docs["roster"]["pros"], N.P.men(D.NOW, self.here["through"])
        self.assertTrue(pros and all(a["any"][i] >= N.R.SURE for i in pros))

    def test_roster(self):
        men = self.docs["roster"]["men"]
        i, stay = next(iter(men)), 2 + N.R.KNOWN.index("stay_r")
        self.stops(lambda n: n["roster"]["men"].update(nobody=men[i]), "not in this season's file")
        self.stops(lambda n: n["roster"]["men"][i].__setitem__(stay, 90.0), "out of range")
        self.stops(lambda n: n["roster"]["teams"].popitem(), "a team missing")
        self.stops(lambda n: n["roster"].update(b=1.15), "weights are out of range")
        self.stops(lambda n: n["roster"].update(pros=[next(m for m, v in men.items() if v[1] == "Sr")]), "a likely pro who is a senior")
        self.stops(lambda n: n["roster"].update(men=dict(list(men.items())[:3600])), "men, down from")

        def better(n):
            for r in n["roster"]["men"].values():
                r[stay] += .6
        self.stops(better, "stay_r moved")

        def swapped(n):
            t = n["roster"]["teams"]
            n["roster"]["teams"] = dict(zip(t, [dict(v) for v in reversed(list(t.values()))]))
        self.stops(swapped, "strengths are not the site's")

    def test_a_scorer_with_no_minutes(self):
        """Florida State v UNC Greensboro, Nov 14, 2010: Tyler McNeely's one free throw in no listed minutes once cost the page the whole game."""
        g = N.scores("2010-11")
        g = g[g.player_id.map(D.players("2010-11").set_index("id").name).eq("Chris Singleton") & g.date.eq("2010-11-14")]
        self.assertEqual(g[["pts", "reb", "ast", "stl", "blk"]].values.tolist(), [[22, 11, 6, 10, 4]])
        self.assertAlmostEqual(float(g.score.iloc[0]), 18.3, 1)
        self.assertTrue((N.scores(D.NOW)["min"] > 0).all(), "and no man is scored for no minutes")

    def test_nba_chances_by_age_and_class(self):
        """A stand-in age (.30) counts only a year or more behind; juniors and seniors have their own pull on lasting."""
        P, z = N.P, D.frozen("players")["cuts"]["12-23"]
        who = D.players(D.NOW).set_index("id")
        a, _ = P.lines(D.NOW, None, z["prior"])
        a = P.table(a, P.lines(D.before(D.NOW), None, z["prior_full"])[0], P.bios(D.SEASONS[-7:]), z["z_ht"]).drop_duplicates("player_id").set_index("player_id")
        filed = who.age.reindex(a.index).astype(float)
        fake = filed.notna() & ((100 * filed).round() % 100 == 30)
        self.assertGreater(int(fake.sum()), 1000)
        self.assertFalse(a.birthday[fake].any())
        self.assertTrue(np.allclose(a.age[a.birthday], filed[a.birthday]), "a birthday is read as it is")
        on = fake & ((filed - 18.3 - a.ci).round() < 1)
        self.assertTrue(on.sum() > 900 and a.age[on].isna().all(), "on schedule: not known")
        self.assertTrue((a.age0[fake & ~on] >= .99).all(), "behind: a year or more older than usual")
        for c in D.frozen("players")["cuts"].values():
            self.assertEqual([len(c["nba"][k]["pull"]) for k in ("any", "reg")], [4, 6])
        ab = z["nba"]["reg"]["pull"]
        fr, so, jr, sr = (float(P.pulled([.8], ab, [c])[0]) for c in (1, 2, 3, 4))
        self.assertEqual(jr, sr)
        self.assertLess(jr, so - .08)
        s = np.log(4)                                                          # .8, by hand: b0 + s x 1.386 + (u + u if back + upper's u) x 1.886 + upper
        self.assertAlmostEqual(jr, 1 / (1 + np.exp(-(ab[0] + ab[1] * s + (ab[2] + ab[3] + ab[5]) * (s + .5) + ab[4]))), places=9)

    def test_best_games(self):
        self.stops(lambda n: n["best-games"]["season"].reverse(), "season is short, out of order")
        self.stops(lambda n: n["best-games"]["all"].pop(0) and n["best-games"]["all"].pop(0) and n["best-games"].update(all=n["best-games"]["all"][20:]), "best game on record")
        self.stops(lambda n: n["best-games"].update(scored=5), "down from")

    def test_best_games_by_role(self):
        r = lambda n: n["best-games"]["roles"]                                                  # noqa: E731
        self.stops(lambda n: n["best-games"].pop("roles"), "can't be told apart")
        self.stops(lambda n: r(n)["bench"]["season"].reverse(), "season by role is short or out of order")
        self.stops(lambda n: r(n)["bench"]["season"].insert(0, r(n)["start"]["season"][0]), "starting and coming off the bench in one game")
        self.stops(lambda n: r(n)["start"].update(season=r(n)["start"]["season"][50:]), "in neither the starters' nor the bench's list")
        g = N.pd.DataFrame(dict(gid=["1"] * 7 + ["2"] * 7, team_id=["9"] * 14, starter=[1] * 5 + [0] * 2 + [1] * 4 + [0] * 3))
        self.assertIsNone(N.by_role(g), "half the box scores name four")
        g = N.pd.concat([g.assign(gid=g.gid + str(i), starter=[1] * 5 + [0] * 2 + ([1] * 4 + [0] * 3 if i == 0 else [1] * 5 + [0] * 2)) for i in range(10)])
        a = N.by_role(g)
        self.assertEqual((len(a["start"]), len(a["bench"])), (95, 38), "the one that names four is in neither")

    def test_win_chance_by_hand(self):
        """Up 10 with five minutes left, even teams, nobody's ball: 10 / sqrt(1.198^2 + 15.6302^2 / 8) = 1.768 of a normal curve, 96.2%."""
        c = lambda *a: 100 * float(W.chance(*(np.float64(x) for x in a)))                       # noqa: E731
        self.assertAlmostEqual(c(10, 300, 0, 0), 96.15, 1)
        self.assertAlmostEqual(c(0, 2400, 0, 0), 50, 6)
        self.assertAlmostEqual(c(-3, 60, -1, 0) + c(3, 60, 1, 0), 100, 6)
        self.assertGreater(c(0, 2400, 0, 5), c(0, 300, 0, 5))                                   # being better is worth less as time runs out

    def test_the_end_is_played_out(self):
        """The last two minutes: a toy game solved by hand, and what the smooth formula got wrong at the end of real ones."""
        P = np.zeros((len(L.NODES), len(L.LEADS), L.LONG, L.PTS))
        P[:, :, 60, 0] = .75                                                                    # one trip a minute: nothing three times in four, else two points
        P[:, :, 60, 2] = .25
        V = L.solve(P, 0.)
        i, mid = L.FAR, len(L.MUS) // 2
        self.assertAlmostEqual(V[60, 0, i - 1, mid], .25, 6)                                    # down 1, our ball, one trip left: score or lose
        self.assertAlmostEqual(V[60, 0, i, mid], .25 + .75 * .5, 3)                             # tied: score, or play overtime, a coin flip
        self.assertAlmostEqual(V[120, 1, i + 1, mid], .75 + .25 * .25, 6)                       # up 1, their ball, a trip each: they miss, or we answer
        c = lambda *a: 100 * float(W.chance(*a))                                                # noqa: E731
        self.assertAlmostEqual(c(1, 5, 1, 0), 92, delta=4)                                      # 367 real ones in the last ten seconds: 92% (the formula alone: 85)
        self.assertLess(c(3, 8, -1, 0), 96.4)                                                   # 443 real ones: 94% (96.4)
        self.assertLess(abs(c(4, 121, 1, 3) - c(4, 119, 1, 3)), 1)                              # no jump where the two meet

    def test_matchups(self):
        """A made-up league with one planted defense: it takes a tenth off everybody, and a fifth more off centers. The fit finds both, and nothing where there is nothing."""
        rows, POS = [], X.POS
        for a in range(12):
            for b in range(12):
                for leg in range(2):
                    for i, q in enumerate(POS):
                        v = (8 + i + a / 3) * (.9 if b == 3 else 1) * (.8 if b == 3 and q == "Center" else 1) * (1.05 if leg else .95)
                        if a != b:
                            rows.append(dict(gid=f"{min(a, b)}-{max(a, b)}-{leg if a < b else 1 - leg}", player_id=f"{a}{q}", opponent_id=str(b), pos=q, site=1 if leg else -1, min=20, pts=v, fga=v, fta=0, fg3a=0))
        p = pd.DataFrame(rows)
        F = X.fit(p, "pts")
        t, n = X.by_position(p, "pts", F)
        o = list(p.opponent_id.factorize()[1])
        total = F[1][:, None] * t
        rest = np.array([k for k in range(12) if o[k] != "3"])
        for i, want in enumerate((.9, .9, .9, .72)):
            self.assertAlmostEqual(total[o.index("3"), i] / total[rest, i].mean(), want, 2)
        self.assertLess(np.ptp(total[rest], axis=0).max(), .025)
        self.assertAlmostEqual(F[2], .05, 2)                                                    # and home is worth its twentieth
        k, _ = X.by_position(p, "pts", F, kt=n.max() * 3)                                       # pulled three parts in four: the gap shrinks, and never crosses
        self.assertTrue(((np.abs(k - 1) <= np.abs(t - 1) + 1e-9) & ((k - 1) * (t - 1) >= -1e-9)).all())
        d, now = self.docs["matchups"], self.here
        self.assertEqual(X.gate(d, d, now), [])
        for r in d["teams"].values():
            for s in X.STATS:
                self.assertEqual(len(r[s][1]), 4)
        cut = {t: v for t, v in list(d["teams"].items())[:200]}
        wild = {t: v | {"pts": [v["pts"][0], [90.] * 4]} for t, v in d["teams"].items()}
        # who beats them: one man's best night against a team, next to his other nights, and nobody twice
        g = pd.DataFrame([dict(player_id="a", team_id="1", opponent_id=str(k % 3 + 2), gid=str(k), date=pd.Timestamp("2026-12-01") + pd.Timedelta(days=k), score=float([1, 2, 3, 2, 1, 2, 9, 4][k]), min=20 if k != 7 else 9, pts=k, reb=0, ast=0, team_pts=70, opp_pts=60) for k in range(8)]
                         + [dict(player_id="b", team_id="1", opponent_id="2", gid=str(k), date=pd.Timestamp("2026-12-01"), score=30., min=30, pts=1, reb=0, ast=0, team_pts=70, opp_pts=60) for k in range(7)])
        got, up = X.beaters(g)
        self.assertEqual(got["2"]["best"], [["a", "1", "6", "2026-12-07", 9.0, 2.1, 6, 0, 0, 70, 60]])          # 15 / 7; his 9 minutes on the 8th and b's seven games don't count
        self.assertEqual((got["2"]["up"], up), ([1, 3], round(100 / 7, 1)))                                      # the 3 against team 4 is exactly his usual, so not over it
        swap = {t: v | {"best": v["best"][::-1]} for t, v in d["teams"].items()}
        self.assertTrue(X.gate(d | {"teams": swap}, d, now) and X.gate(d | {"up": 60}, d, now))
        for bad in (d | {"teams": cut}, d | {"teams": wild}, d | {"nights": d["nights"] // 2}, d | {"teams": d["teams"] | {"0": next(iter(d["teams"].values()))}}):
            self.assertTrue(X.gate(bad, d, now))

    def test_wild(self):
        """Fresno State 98, UNLV 96 (Feb 3, 2026): down 5 with 6 seconds left and won in regulation, read off ESPN's play-by-play order."""
        a = W.games("2025-26").set_index("gid").loc["401828930"]
        self.assertEqual((a.hp, a.ap, a.ot, a.down, a.left, a.period), (98, 96, 0, 5, 6, 2))
        d, now = self.docs["wild"], self.here
        self.assertEqual(W.gate(d, d, now), [])
        for k, v in (("games", 5), ("typical", 9), ("under5", [d["games"] // 5, d["games"]]), ("wildest", d["wildest"][::-1]), ("comebacks", d["wildest"])):
            self.assertTrue(W.gate(d | {k: v}, None, now), k)
        self.assertTrue(W.gate(d, d | {"games": d["games"] + 1}, now))
        # Dec 29, 2026: ESPN rewrote two logs and the site stopped trusting them. Games may go for that and for nothing else
        two = d | {"games": d["games"] - 2, "no": [d["no"][0] + 2, *d["no"][1:]], "under5": [d["under5"][0], d["games"] - 2]}
        self.assertEqual(W.gate(two, d, now), [])
        self.assertTrue(W.gate(two | {"games": d["games"] - 3, "no": [d["no"][0] + 2, d["no"][1] + 1, d["no"][2]], "under5": [0, d["games"] - 3]}, d, now))
        self.assertTrue(W.gate(two | {"no": d["no"]}, d, now))
        # and a game after the replay stops takes its margin from the prediction locked before it, so every one of them has a line or a reason
        lk, g, mu = D.rd("cbb", "predictions", "games-locked-" + D.NOW), D.games(D.NOW), W.pregame(D.NOW)
        at = {(str(x.date)[:10], x.home, x.away): x.gid for x in g.itertuples()}
        self.assertGreaterEqual(sum(lk["days"][i] < str(TODAY) for i in lk["d"]), 11)
        for i, h, b, m in zip(lk["d"], lk["h"], lk["a"], lk["m"]):
            if lk["days"][i] >= str(TODAY):
                continue
            self.assertAlmostEqual(mu[at[lk["days"][i], str(lk["teams"][h][0]), str(lk["teams"][b][0])]], m / 10)

    def test_a_failure_writes_nothing_and_a_pass_writes_all(self):
        real, sched = N.build, self.sched
        with tempfile.TemporaryDirectory() as t:
            N.build = lambda *a: (copy.deepcopy(self.docs), None)
            try:
                self.assertIn("14 files", N.run(D.NOW, TODAY, sched, t))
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
        names = [(N.M, "docs"), (N.K, "docs"), (N.R, "docs"), (N.S, "docs"), (N.W, "docs"), (N, "headed"), (N, "translate"), (N, "twins"), (N, "best_games"), (N, "made"), (N, "roster")]           # only which files are made is asked here
        real = [getattr(m, k) for m, k in names]
        N.M.docs, N.K.docs = lambda *a, **k: {"march": {}, "wins": {}, "big-games": {}}, lambda *a: {"portal": {}}
        N.R.docs = N.S.docs = N.W.docs = lambda *a: {}
        N.headed = N.translate = N.twins = N.best_games = N.made = lambda *a: {}
        N.roster = lambda *a: ({}, {})
        try:
            self.assertIn("march", N.build(D.NOW, dt.date(Y + 1, 2, 26), self.sched + [x])[0])
            new, held = N.build(D.NOW, dt.date(Y + 1, 2, 27), self.sched + [x])
            self.assertFalse({"march", "wins", "big-games"} & set(new))
            self.assertIn("portal", new)
            self.assertIn("held", held)
            self.assertIn("march", N.build(D.NOW, dt.date(Y + 1, 2, 28), self.sched)[0])
            self.assertNotIn("march", N.build(D.NOW, dt.date(Y + 1, 3, 1), self.sched)[0], "and by March 1 whatever the schedule says")
        finally:
            for (m, k), f in zip(names, real):
                setattr(m, k, f)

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
