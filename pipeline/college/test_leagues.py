"""The league each team was in, and who won each tournament, as the site serves them (B675 and B676, Jan 1 2027).
python3 test_leagues.py"""
import contextlib
import gzip
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]
import confrec as CR  # noqa: E402
import events as V  # noqa: E402
import finishes as F  # noqa: E402

CBB = os.path.join(HERE, "..", "..", "public", "cbb")
CONF = {"a": "20", "b": "20", "c": "20", "d": "20", "e": "18"}


def rows(*games, stype=2):
    return [[str(i), f"2010-03-0{i + 1}", h, a, hs, as_, stype, None, note] for i, (h, a, hs, as_, note) in enumerate(games)]


def won(out, event="Conference tournament"):
    return [t for t, es in out.items() for e in es if e["event"] == event and e["champion"]]


class Leagues(unittest.TestCase):
    def test_served(self):
        """The leagues served are ESPN's standings of that season, and the ones each team's league games say: two sources."""
        for s in F.MISPLACED:
            T, G = (V.rd(os.path.join(CBB, d, f"{s}.json.gz")) for d in ("teams", "games"))
            served = {t["id"]: str(t["conf"]) for t in T["teams"]}
            seed = {t: v["conf"] for t, v in CR.leagues(s, {t: {"conf": c} for t, c in served.items()}).items()}
            self.assertEqual(served, seed, s)
            with open(CR.LEAGUES) as fh:
                d1 = json.load(fh)["seasons"][s]
            games = F.leagues(s, T["teams"], [dict(zip(G["cols"], r)) for r in G["rows"]])
            self.assertEqual({t: served[t] for t in d1}, {t: games[t] for t in d1}, s)
            P = V.rd(os.path.join(CBB, "s", f"{s}.json.gz"))
            i = P["cols"].index("conf")
            self.assertEqual([p[1] for p in P["players"] if p[2] in served and str(p[i]) != served[p[2]]], [], s)

    def test_cases(self):
        """Read on ESPN's standings pages: Murray State was in the OVC, not the Missouri Valley it joined in 2022."""
        t = {k: {"conf": "18"} for k in ("93", "2636", "324", "233")}
        self.assertEqual({k: v["conf"] for k, v in CR.leagues("2009-10", t).items()}, {"93": "20", "2636": "25", "324": "6", "233": "57"})
        self.assertEqual(CR.leagues("2013-14", {"93": {"conf": "20"}})["93"]["conf"], "20", "every other season stays as ESPN has it")

    def test_divisions(self):
        doc = {"children": [{"id": "23", "children": [{"id": "37", "standings": {"entries": [{"team": {"id": "1"}}]}}]}, {"id": "20", "standings": {"entries": [{"team": {"id": "2"}}]}}]}
        self.assertEqual(CR.parse_leagues(doc), {"1": "23", "2": "20"}, "a team under a division is in the league above it")


class Events(unittest.TestCase):
    def test_served(self):
        for p in ("put_leagues_right.py", os.path.join("coaching", "events.py")):
            r = subprocess.run([sys.executable, "-W", "ignore", os.path.join(HERE, p), "check"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_final(self):
        semis = [("a", "b", 70, 60, "OVC TOURNAMENT - SEMIFINAL"), ("c", "d", 70, 60, "OVC TOURNAMENT - SEMIFINAL")]
        self.assertEqual(won(V.others(rows(*semis, ("a", "c", 50, 60, "OVC TOURNAMENT - FINAL")), CONF)), ["c"])
        self.assertEqual(won(V.others(rows(*semis, ("a", "c", 50, 60, "OVC TOURNAMENT")), CONF)), ["c"], "a full bracket needs no word from ESPN")
        self.assertEqual(won(V.others(rows(*semis), CONF)), [], "called off after the semifinals, as in March 2020")
        self.assertEqual(won(V.others(rows(("a", "b", 70, 60, "SEC MEN'S CHAMPIONSHIP - 1st ROUND")), CONF)), [], "called off after one game")

    def test_third_place(self):
        g = [("a", "c", 77, 64, "NIT - Championship"), ("b", "d", 74, 76, "NIT - Consolation")]
        self.assertEqual(won(V.others(rows(*g, stype=3), CONF), "NIT"), ["a"], "Memphis, not Louisiana Tech, in 2021")

    def test_best_of_three(self):
        g = [("a", "b", 7, 6, "CBI CHAMPIONSHIP SERIES - GAME 1"), ("b", "a", 7, 6, "CBI CHAMPIONSHIP SERIES - GAME 2"), ("a", "b", 7, 6, "CBI CHAMPIONSHIP SERIES - GAME 3")]
        out = V.others(rows(*g, stype=3), CONF)
        self.assertEqual((won(out, "CBI"), out["a"][0]["w"], out["a"][0]["l"]), (["a"], 2, 1))

    def test_two_leagues(self):
        self.assertEqual(V.others(rows(("a", "e", 70, 60, "SOME TOURNAMENT - FINAL")), CONF), {})

    def test_a_stored_bundle_is_put_right(self):
        """B686: the nightly build read finished seasons from bundles made before the fix, and served their champions again."""
        spec = importlib.util.spec_from_file_location("coaching_build", os.path.join(HERE, "coaching", "build.py"))     # CBB Savant's is build.py too
        B = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(B)
        old = {"event": "Conference tournament", "conf": "2", "w": 1, "l": 0, "champion": True}      # Syracuse, March 2020: called off
        stored = lambda s: {"season": s, "cts": {("183", "jim"): {"tournament": {"seed": None, "other": [dict(old)]}}, ("183", "x"): {}}}
        seen = {}
        with mock.patch.object(B, "inputs", lambda: {"R": {"seasons": {"2019-20": 1}}}), mock.patch.object(B, "season_list", lambda: ["2019-20"]), \
                mock.patch.object(B, "bundle_path", lambda s: HERE), mock.patch.object(B, "load_bundle", stored), \
                mock.patch.object(B, "transfer_values", lambda b, p: b), mock.patch.object(B, "transfer_gate", lambda b, p: None), \
                mock.patch.object(B, "pass_two", lambda b, I, p: seen.update(b)), mock.patch.object(sys, "argv", ["build.py", "--merge", "2026-27"]):
            B.main()
        self.assertEqual(seen["2019-20"]["cts"]["183", "jim"]["tournament"], {"seed": None, "other": [dict(old, champion=False)]})
        self.assertEqual(V.put_on(stored("2001-02"), V.finished())["cts"]["183", "jim"]["tournament"]["other"], [old], "a season without games here stays")

    def test_refresh_refuses_a_wrong_champion(self):
        """B686: and if one comes back another way, the refresh keeps the files the site has."""
        import cloud_cbcs as CL
        import games as GM
        for champion, rc, left in ((True, 1, ["old.json.gz"]), (False, 0, ["jim.json.gz"])):
            with tempfile.TemporaryDirectory() as repo:
                public = os.path.join(repo, "public")
                os.makedirs(os.path.join(public, "cbcs", "c"))
                os.symlink(os.path.abspath(CBB), os.path.join(public, "cbb"))
                open(os.path.join(public, "cbcs", "c", "old.json.gz"), "w").close()
                ev = {"event": "Conference tournament", "conf": "2", "w": 1, "l": 0, "champion": champion}

                def build(cmd):
                    c = os.path.join(cmd[-1], "cbcs", "c")
                    os.makedirs(c)
                    with gzip.open(os.path.join(c, "jim.json.gz"), "wt") as fh:
                        json.dump({"name": "Jim", "seasons": [{"season": "2019-20", "team": "183", "tournament": {"other": [ev]}}]}, fh)
                    return 0
                with mock.patch.object(GM, "run", lambda *a, **k: None), mock.patch.object(CL, "refresh_current_rosters", lambda p: 0), \
                        mock.patch.object(CL.subprocess, "call", build), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(CL.refresh(repo), rc)
                self.assertEqual(os.listdir(os.path.join(public, "cbcs", "c")), left)


if __name__ == "__main__":
    unittest.main()
