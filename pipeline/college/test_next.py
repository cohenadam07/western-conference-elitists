"""test_next.py: the morning rebuild of March odds, wins needed, best games and the rest (next_refresh.py). The odds add up, the same inputs give the
same bytes, and the gate stops what it should and then writes nothing.

    python3 test_next.py        about three minutes, committed files only; the rest of the season is made up here, nothing is written
"""
import copy
import datetime as dt
import os
import tempfile
import unittest

import next_data as D                       # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

import next_march as M
import next_refresh as N
import next_wild as W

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
        cls.docs["portal"] = dict(N.K.docs(D.NOW, D.logs(D.NOW).date.max().date().isoformat())["portal"], through=cls.here["through"])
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
        import predictions as PR
        gm, lg = D.F.games(D.NOW), D.F.logs(D.NOW)                             # its files, cut on the same day as this one's
        S = D.F.Season(D.NOW, gm=gm[gm.date < str(TODAY)].reset_index(drop=True), lg=lg[lg.date < str(TODAY)].reset_index(drop=True))
        games, _ = M.coming(self.sched, D.NOW, str(TODAY))
        said = PR.Model(D.NOW, TODAY, S=S).predict(games.assign(gid=games.gid.astype(str)).to_dict("records"))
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
        d = dict(teams=dict(a=dict(p=10, c=2, b=1.0)), men=men, conf=[.5, 0.0], fill=dict(n=10, r=[0, 0], z=[0, 0]), cap=.95, b=1.2)
        # he brings 1 + 2 x 1 + .5 x .2 = 3.1. The rest 10. 1 + 1.2 x .5 x 13.1 = 8.86
        self.assertAlmostEqual(N.R.project(d, "a", men), 8.86, places=6)
        self.assertAlmostEqual(N.R.project(d, "a", [m for m in men if m != "new"]), 7.0, places=6, msg="an open spot worth nothing")

    def test_roster(self):
        men = self.docs["roster"]["men"]
        i, stay = next(iter(men)), 2 + N.R.KNOWN.index("stay_r")
        self.stops(lambda n: n["roster"]["men"].update(nobody=men[i]), "not in this season's file")
        self.stops(lambda n: n["roster"]["men"][i].__setitem__(stay, 90.0), "out of range")
        self.stops(lambda n: n["roster"]["teams"].popitem(), "a team missing")
        self.stops(lambda n: n["roster"].update(b=2.0), "weights are out of range")
        self.stops(lambda n: n["roster"].update(men=dict(list(men.items())[:3600])), "men, down from")

        def better(n):
            for r in n["roster"]["men"].values():
                r[stay] += .6
        self.stops(better, "stay_r moved")

        def swapped(n):
            t = n["roster"]["teams"]
            n["roster"]["teams"] = dict(zip(t, [dict(v) for v in reversed(list(t.values()))]))
        self.stops(swapped, "strengths are not the site's")

    def test_best_games(self):
        self.stops(lambda n: n["best-games"]["season"].reverse(), "season is short, out of order")
        self.stops(lambda n: n["best-games"]["all"].pop(0) and n["best-games"]["all"].pop(0) and n["best-games"].update(all=n["best-games"]["all"][20:]), "best game on record")
        self.stops(lambda n: n["best-games"].update(scored=5), "down from")

    def test_win_chance_by_hand(self):
        """Up 10 with five minutes left, even teams, nobody's ball: 10 / sqrt(1.198^2 + 15.6302^2 / 8) = 1.768 of a normal curve, 96.2%."""
        c = lambda *a: 100 * float(W.chance(*(np.float64(x) for x in a)))                       # noqa: E731
        self.assertAlmostEqual(c(10, 300, 0, 0), 96.15, 1)
        self.assertAlmostEqual(c(0, 2400, 0, 0), 50, 6)
        self.assertAlmostEqual(c(-3, 60, -1, 0) + c(3, 60, 1, 0), 100, 6)
        self.assertGreater(c(0, 2400, 0, 5), c(0, 300, 0, 5))                                   # being better is worth less as time runs out

    def test_wild(self):
        """Fresno State 98, UNLV 96 (Feb 3, 2026): down 5 with 6 seconds left and won in regulation, read off ESPN's play-by-play order."""
        a = W.games("2025-26").set_index("gid").loc["401828930"]
        self.assertEqual((a.hp, a.ap, a.ot, a.down, a.left, a.period), (98, 96, 0, 5, 6, 2))
        d, now = self.docs["wild"], self.here
        self.assertEqual(W.gate(d, d, now), [])
        for k, v in (("games", 5), ("typical", 9), ("under5", [d["games"] // 5, d["games"]]), ("wildest", d["wildest"][::-1]), ("comebacks", d["wildest"])):
            self.assertTrue(W.gate(d | {k: v}, None, now), k)
        self.assertTrue(W.gate(d, d | {"games": d["games"] + 1}, now))

    def test_a_failure_writes_nothing_and_a_pass_writes_all(self):
        real, sched = N.build, self.sched
        with tempfile.TemporaryDirectory() as t:
            N.build = lambda *a: (copy.deepcopy(self.docs), None)
            try:
                self.assertIn("13 files", N.run(D.NOW, TODAY, sched, t))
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
        names = [(N.M, "docs"), (N.K, "docs"), (N.R, "docs"), (N.S, "docs"), (N, "headed"), (N, "translate"), (N, "twins")]           # only which files are made is asked here
        real = [getattr(m, k) for m, k in names]
        N.M.docs, N.K.docs = lambda *a, **k: {"march": {}, "wins": {}, "big-games": {}}, lambda *a: {"portal": {}}
        N.R.docs = N.S.docs = lambda *a: {}
        N.headed = N.translate = N.twins = lambda *a: {}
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
