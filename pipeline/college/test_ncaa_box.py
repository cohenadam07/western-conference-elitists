"""2011-12 and 2012-13: the NCAA's box scores where ESPN's are blank (ncaa_box.py). Run: python3 test_ncaa_box.py"""
import gzip
import json
import os
import sys
import unittest
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import confrec as CR  # noqa: E402
import config as C  # noqa: E402
import espn_cbb as E  # noqa: E402
import ncaa_box as NB  # noqa: E402
import sanity as SAN  # noqa: E402

CBB = os.path.join(HERE, "..", "..", "public", "cbb")
S = "2011-12"


def rd(*p):
    with gzip.open(os.path.join(CBB, *p[:-1], p[-1] + ".json.gz")) as fh:
        return json.loads(fh.read())


def line(name, mins, pts, starter=0, **k):
    """One NCAA line: pts from free throws, the rest as given."""
    v = dict.fromkeys(NB.STAT, 0) | dict(pts=pts, ftm=pts, fta=pts) | k
    return [name, mins] + [v[x] for x in NB.STAT] + [starter]


def side(team, pts, n=8):
    """Eight men, 200 minutes, `pts` points: the first scores them all."""
    return [line(f"MAN{i}.{team}", 25, pts if i == 0 else 0, int(i < 5), oreb=1) for i in range(n)]


class Fill(unittest.TestCase):
    """The rules, on a made-up game A 70, B 60."""

    def setUp(self):
        self.keep = dict(NB._DOC)
        self.rec = {"contest": "1", "ot": 0, "final": {"A": 70, "B": 60}, "lines": {"A": side("A", 70), "B": side("B", 60)}}
        names = {f"{t}|MAN{i}.{t}": f"{t}{i}" for t in "AB" for i in range(8)}
        NB._DOC[S] = {"cols": list(NB.COLS), "names": names, "shown": {}, "games": {"g": self.rec}}

    def tearDown(self):
        NB._DOC.clear()
        NB._DOC.update(self.keep)

    def run_fill(self, a=0, b=0, score=(70, 60), season=S):
        """ESPN has a's and b's points on each team's first man. -> what fill() said, the teams, the players"""
        teams = {"A": dict(conf="1", score=score[0]), "B": dict(conf="2", score=score[1])}
        players = [dict(dict.fromkeys(NB.STAT, 0.0), eid=f"{t}{i}", name=f"Man {t}{i}", team=t, starter=False, dnp=False, pos="G", jersey=str(i), min=0.0, reb=0.0, pts=float(p if i == 0 else 0))
                   for t, p in (("A", a), ("B", b)) for i in range(8)]
        return NB.fill(season, "g", teams, players), teams, players

    def total(self, players, t, k="pts"):
        return sum(p[k] for p in players if p["team"] == t and not p["dnp"])

    def test_a_blank_box_takes_the_ncaas(self):
        done, teams, pl = self.run_fill()
        self.assertEqual(done, {"A": "ncaa", "B": "ncaa"})
        self.assertEqual((self.total(pl, "A"), self.total(pl, "B"), self.total(pl, "A", "min")), (70, 60, 200))
        self.assertEqual((pl[0]["name"], pl[0]["pos"]), ("Man A0", "G"))             # ESPN's name and listing stay
        self.assertEqual(sum(p["starter"] for p in pl), 10)

    def test_espns_good_box_is_never_touched(self):
        done, _, pl = self.run_fill(70, 60)
        self.assertEqual(done, {})
        self.assertEqual(self.total(pl, "A", "oreb"), 0)
        done, _, pl = self.run_fill(70, 0)                                           # one good side: only the other is filled
        self.assertEqual((done, self.total(pl, "A", "oreb"), self.total(pl, "B")), ({"B": "ncaa"}, 0, 60))

    def test_espns_final_stands_where_its_box_adds_up_to_it(self):
        # Colorado 70, Colorado State 61: the NCAA's page stopped at 42-22
        done, teams, pl = self.run_fill(75, 61, score=(75, 61))
        self.assertEqual((done, teams["A"]["score"]), ({}, 75))

    def test_a_game_espn_scored_0_0_takes_the_ncaas_final(self):
        done, teams, _ = self.run_fill(score=(0, 0))
        self.assertEqual((teams["A"]["score"], teams["B"]["score"], len(done)), (70, 60, 2))

    def test_what_does_not_add_up_is_left_for_the_box_gate(self):
        """The failure: every one of these leaves ESPN's blank box alone, and the game fails config.BOX_GATE."""
        good = self.rec["lines"]["A"]
        for why, bad in (("points", side("A", 69)), ("minutes", [x[:1] + [x[1] / 2] + x[2:] for x in good]), ("no lines", []),
                         ("a scorer with no name", [["12"] + good[0][1:]] + good[1:]), ("another team's men", [["STRANGER.A"] + good[0][1:]] + good[1:])):
            self.rec["lines"]["A"] = bad
            done, _, pl = self.run_fill()
            self.assertNotIn("A", done, why)
            self.assertEqual(self.total(pl, "A"), 0, why)

    def test_no_other_season_asks_for_it(self):
        self.assertEqual(NB.SEASONS, ("2011-12", "2012-13"))
        self.assertEqual(self.run_fill(season="2013-14")[0], {})


class Files(unittest.TestCase):
    def test_the_download_is_pinned(self):
        for s in NB.SEASONS:
            for rel, (name, sha) in NB.FILES[s].items():
                self.assertRegex(sha, r"^[0-9a-f]{64}$", (s, rel, name))

    def test_a_game_listed_twice_is_one_game(self):
        self.assertFalse(set(E.SAME_GAME) & set(E.SAME_GAME.values()))
        for s in NB.SEASONS:
            G = rd("games", s)
            c = {k: i for i, k in enumerate(G["cols"])}
            on = {r[c["gid"]] for r in G["rows"]}
            self.assertFalse(on & set(E.SAME_GAME), s)
            twice = [k for k, n in Counter((r[c["date"]], frozenset((r[c["home"]], r[c["away"]]))) for r in G["rows"]).items() if n > 1]
            self.assertEqual(twice, [], s)

    def test_every_team_is_in_the_league_it_was_in(self):
        for s, n in (("2011-12", 345), ("2012-13", 347)):
            m = E.as_played(s)
            self.assertEqual(len(m), n)
            T = {t["id"]: str(t["conf"]) for t in rd("teams", s)["teams"]}
            self.assertEqual({t: m[t] for t in T}, T, s)
        a, b = E.as_played("2011-12"), E.as_played("2012-13")
        self.assertEqual([a["57"], a["142"], a["245"], a["277"], a["41"]], ["23", "8", "8", "4", "4"])        # Florida; Missouri and Texas A&M in the Big 12, West Virginia and UConn in the Big East
        self.assertEqual([b["142"], b["245"], b["277"], b["2628"], b["41"]], ["23", "23", "8", "8", "4"])     # a year later: the SEC twice, the Big 12 twice, UConn still Big East


class Published(unittest.TestCase):
    """What is on the site."""

    def test_the_index_credits_the_source_on_these_seasons_and_no_other(self):
        for x in rd("index")["seasons"]:
            self.assertEqual(x.get("box_from"), NB.SOURCE if x["season"] in NB.SEASONS else None, x["season"])
            if x["season"] in NB.SEASONS:
                self.assertGreaterEqual(x["box_gate"], C.BOX_GATE)
        page = open(os.path.join(CBB, "..", "college-basketball-savant.html"), encoding="utf8").read()
        for must in ("https://sportsdataverse.org", "https://creativecommons.org/licenses/by/4.0/", "x.box_from"):
            self.assertIn(must, page)

    def logs(self, s):
        """{man: Counter of his totals} and {(game, team): points}, from the team files alone"""
        men, pts = defaultdict(Counter), Counter()
        for f in sorted(os.listdir(os.path.join(CBB, "t", s))):
            t = rd("t", s, f[:-8])
            for i, rows in t["log"].items():
                e = t["roster"][int(i)][0]
                for r in rows:
                    men[e].update(dict(g=1, pts=r[8], fgm=r[9], fg3m=r[11], ftm=r[13], reb=r[15], ast=r[16], stl=r[18], blk=r[19]))
                    pts[r[0], t["team"]] += r[8]
        return men, pts

    def test_the_lines_add_up_and_the_leaders_are_the_ncaas(self):
        """The player lines on the site against the games table, and the national leaders the NCAA's record book names."""
        for s, want in LEADERS.items():
            men, pts = self.logs(s)
            who = {p[0]: p[1] for p in rd("s", s)["players"]}
            G = rd("games", s)
            c = {k: i for i, k in enumerate(G["cols"])}
            rows = [r for r in G["rows"] if not r[c["non_d1"]]]
            off = [r[0] for r in rows if (pts[r[0], r[c["home"]]], pts[r[0], r[c["away"]]]) != (r[c["home_pts"]], r[c["away_pts"]])]
            self.assertLess(len(off), 40, s)
            self.assertGreater(1 - len(off) / len(rows), .99, s)
            for stat, name, games, total in want:
                self.assertIn((games, total), [(men[e]["g"], men[e][stat]) for e, n in who.items() if n == name], (s, stat, name))

    def test_everybody_who_played_has_a_class(self):
        """Jan 1, 2027: Darius Miller, a Kentucky senior, showed only "Guard". ESPN has no class for most men who went pro; the NCAA's rosters do."""
        known = {}
        for s in NB.SEASONS:
            d = rd("s", s)
            i, n, c, m = (d["cols"].index(k) for k in ("id", "name", "cls", "min"))
            self.assertEqual([p[n] for p in d["players"] if not p[c] and p[m] > 30], [], s)
            known[s] = {str(p[i]): (p[n], p[c]) for p in d["players"]}
        for s, e, want in (("2011-12", "41760", ("Draymond Green", "Sr")), ("2011-12", "51394", ("Jae Crowder", "Sr")), ("2011-12", "56933", ("Branden Dawson", "Fr")),
                           ("2011-12", "51064", ("Joe Harris", "So")), ("2012-13", "51064", ("Joe Harris", "Jr")), ("2012-13", "62208", ("Tyrone Wallace", "Fr"))):
            self.assertEqual(known[s][e], want)
        self.assertIn(("Darius Miller", "Sr"), known["2011-12"].values())

    def test_conference_records_are_espns_standings(self):
        for s in NB.SEASONS:
            rec, T = CR.records(s, lambda *a: None), {t["id"]: [t["cw"], t["cl"]] for t in rd("teams", s)["teams"]}
            self.assertGreaterEqual(len(rec), 344)
            self.assertEqual({t: list(v) for t, v in rec.items()}, {t: T.get(t) for t in rec}, s)


# The national leaders as the NCAA's Division I record book prints them (its annual champions, and the top ten scorers): what,
# who, games, total. Read Jan 1 2027. 35 of 37 agree to the last one. Brickman is 289 there and 290 in the NCAA's own box scores;
# Strickland is 36 and 150 there, and his March 3 game is out here, as its lines are two points short of the final in both sources.
LEADERS = {
    "2011-12": [
        ("pts", "Reggie Hamilton", 36, 942),
        ("pts", "Damian Lillard", 32, 784),
        ("pts", "Doug McDermott", 35, 801),
        ("pts", "Shane Gibson", 32, 705),
        ("pts", "CJ McCollum", 35, 766),
        ("pts", "Terrell Stoglin", 32, 690),
        ("pts", "Gerardo Suero", 32, 689),
        ("pts", "Nate Wolters", 34, 721),
        ("pts", "Frank Gaines", 30, 635),
        ("pts", "Kevin Murphy", 33, 681),
        ("fg3m", "John Jenkins", 35, 134),
        ("reb", "O.D. Anosike", 31, 388),
        ("ast", "Scott Machado", 33, 327),
        ("ast", "Kendall Marshall", 36, 351),
        ("stl", "Fuquan Edwin", 34, 102),
        ("blk", "Anthony Davis", 40, 186),
        ("fgm", "Ricardo Ratliffe", 35, 210),
        ("ftm", "Robby Ptacek", 29, 126),
        ("fg3m", "Nick Barbour", 31, 108),
    ],
    "2012-13": [
        ("pts", "Erick Green", 32, 801),
        ("pts", "Doug McDermott", 36, 834),
        ("pts", "Lamont Jones", 34, 769),
        ("pts", "Nate Wolters", 33, 735),
        ("pts", "Travis Bader", 33, 730),
        ("pts", "Isaiah Canaan", 31, 676),
        ("pts", "Tyler Haws", 36, 780),
        ("pts", "Kyle Vinales", 30, 649),
        ("pts", "Shane Gibson", 29, 626),
        ("fg3m", "Travis Bader", 33, 139),
        ("reb", "O.D. Anosike", 32, 364),
        ("ast", "Jason Brickman", 34, 290),
        ("ast", "Dexter Strickland", 35, 146),
        ("stl", "Duke Mondy", 33, 100),
        ("blk", "Chris Obekpa", 33, 133),
        ("fgm", "Taylor Smith", 32, 211),
        ("ftm", "Nik Cochran", 34, 116),
        ("fg3m", "Tyrus McGee", 35, 96),
    ],
}

class Real(unittest.TestCase):
    """The two men past a bound of sanity.py who were counted by hand."""
    def test_let_through_only_as_counted(self):
        reg = SAN.load(SAN.PUBLIC, "registry.json")
        rows = {x["season"]: x for x in SAN.load(SAN.PUBLIC, "index.json")["seasons"]}
        for (season, man), _ in SAN.COUNTED.items():
            doc = SAN.load(SAN.PUBLIC, f"s/{season}.json")
            bad = lambda: [x for x in SAN.check_season(season, doc, None, reg, rows[season])[0] if "tov_pct (r)" in x]          # noqa: E731,B023
            v, ids, n = doc["values"]["tov_pct"]["r"], [p[0] for p in doc["players"]], doc["samples"]["n_u"]
            self.assertEqual(bad(), [])
            at = ids.index(man)
            v[at] += 1
            self.assertEqual(len(bad()), 1, "a number that is not his count")
            v[at] -= 1
            v[next(i for i, p in enumerate(doc["players"]) if p[11] and i != at and (n[i] or 0) >= 100)] = 55.0
            self.assertEqual(len(bad()), 1, "another man past the bound")

    def test_whole_minutes(self):
        rows = [{"min": x} for x in (39.96, 31.5, 31.4, 30.2, 25.1, 20.0, 12.3, 9.04, 0.5, 0.0)]
        self.assertEqual([r["min"] for r in NB.whole(rows, 200)], [40, 32, 31, 30, 25, 20, 12, 9, 1, 0])


if __name__ == "__main__":
    unittest.main()
