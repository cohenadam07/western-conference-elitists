"""test_live_moves.py — the season in progress ahead of the Mac's coach registry (B02, B116, B83; Dec 18 2026).

    python3 -W ignore pipeline/basketball/coaching/test_live_moves.py

Two faults with one cause: the registry (registry.py, a Mac step) is some days old in the cloud.
  * B02/B116: a coach's stints were the registry's stretches, his header the games. Every active coach's stints read a
    few games short (Mitch Johnson's Spurs 114-70 under 117-70; Mark Daigneault's Thunder 286-219 under 289-219).
  * B83: a coaching change after the registry's last look never arrived. Sacramento fired Doug Christie on Dec 3 2026
    and named Mike Woodson interim (AP; the Kings were 2-19); two weeks on every Kings game was still Christie's.
On the code before the fix build.late_moves, build.live_tenures and refresh_live.moves_check do not exist.
Also B120 (ESPN's stray challenge copy, gamefile) and B74 (a box taken before it settled, espn_games.unsettled).
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import build as B          # noqa: E402
import refresh_live as R   # noqa: E402

S = "2026-27"
MOVES = ([("2026-11-28", "WAS", "keefebr01c", "fired", "u", "n"), ("2026-11-28", "WAS", "caporad99c", "interim", "u", "n"),
          ("2026-12-03", "SAC", "woodsmi01c", "interim", "u", "n"),
          ("2026-06-23", "DAL", "maydu99c", "hired", "u", "n"),          # a summer hire: the registry has him
          ("2026-12-10", "CHO", "nobody99c", "interim", "u", "n"),       # Basketball-Reference's code, no page for him
          ("2027-10-20", "SAC", "leech01c", "hired", "u", "n")],         # next season's move: not this season's games
         ("fired", "mutual", "resigned"), ("hired", "interim"))
COACHES = {k: {} for k in ("chrisdo01c", "woodsmi01c", "keefebr01c", "caporad99c", "maydu99c", "leech01c")}


def ten(team, coach, first, last, g=0, w=0, **kw):
    return dict(season=S, team=team, coach=coach, first=first, last=last, g=g, w=w, l=g - w, pg=0, pw=0, pl=0, **kw)


def logs(*team_dates):
    return [dict(team=t, date=d) for t, ds in team_dates for d in ds]


class LateMoves(unittest.TestCase):
    LOGS = logs(("SAC", ["2026-10-21", "2026-12-02", "2026-12-06", "2026-12-08"]),
                ("WAS", ["2026-10-21", "2026-11-28", "2026-11-30"]), ("DAL", ["2026-10-22"]), ("CHA", ["2026-10-22", "2026-12-12"]))

    def test_a_move_the_registry_has_not_seen(self):
        tb = {(S, "SAC"): [ten("SAC", "chrisdo01c", "2026-10-21", "2026-12-06")],
              (S, "WAS"): [ten("WAS", "keefebr01c", "2026-10-21", "2026-11-28"), ten("WAS", "caporad99c", "2026-11-30", "2026-11-30")],
              (S, "DAL"): [ten("DAL", "maydu99c", "2026-10-22", "2026-10-22")]}
        late = B.late_moves(S, self.LOGS, tb, COACHES, MOVES)
        # Washington and Dallas the registry already has; Charlotte's man has no page
        self.assertEqual(late, {"SAC": [("2026-12-03", "woodsmi01c")]})
        gc = lambda d: B.game_coach(S, "SAC", d, "RS", None, {}, tb, {S}, late)                         # noqa: E731
        self.assertEqual([gc(d) for d in ("2026-12-02", "2026-12-03", "2026-12-06", "2026-12-08")],
                         ["chrisdo01c", "chrisdo01c", "woodsmi01c", "woodsmi01c"])
        # the registry's own game-id assignment (Dec 6 at Denver: Christie's in the Dec 10 registry) is outranked
        self.assertEqual(B.game_coach(S, "SAC", "2026-12-06", "RS", "0022600999", {"0022600999": {"SAC": "chrisdo01c"}}, tb, {S}, late),
                         "woodsmi01c")
        # a finished season is never touched
        self.assertEqual(B.game_coach("2025-26", "SAC", "2026-12-06", "RS", "x", {"x": {"SAC": "chrisdo01c"}}, tb, {S}, late), "chrisdo01c")

    def test_caught_up(self):
        tb = {(S, "SAC"): [ten("SAC", "chrisdo01c", "2026-10-21", "2026-12-02"), ten("SAC", "woodsmi01c", "2026-12-06", "2026-12-06")],
              (S, "WAS"): [ten("WAS", "keefebr01c", "2026-10-21", "2026-11-28"), ten("WAS", "caporad99c", "2026-11-30", "2026-11-30")]}
        self.assertEqual(B.late_moves(S, self.LOGS, tb, COACHES, MOVES), {})

    def test_game_on_the_day_of_the_move_stays(self):
        # Washington relieved Keefe hours after the Nov 28 loss: that game is his
        tb = {(S, "WAS"): [ten("WAS", "keefebr01c", "2026-10-21", "2026-11-30")]}
        late = B.late_moves(S, self.LOGS, tb, COACHES, MOVES)
        self.assertEqual(late["WAS"], [("2026-11-28", "caporad99c")])
        self.assertEqual(B.game_coach(S, "WAS", "2026-11-28", "RS", None, {}, tb, {S}, late), "keefebr01c")
        self.assertEqual(B.game_coach(S, "WAS", "2026-11-30", "RS", None, {}, tb, {S}, late), "caporad99c")


class LiveTenures(unittest.TestCase):
    def rows(self):
        out = []
        for i, (d, w) in enumerate([("2026-10-21", 1), ("2026-11-01", 0), ("2026-12-02", 0)]):
            out.append(dict(season=S, team="SAC", coach="chrisdo01c", date=d, type="RS", w=w))
        out += [dict(season=S, team="SAC", coach="woodsmi01c", date="2026-12-06", type="RS", w=0),
                dict(season=S, team="SAC", coach="woodsmi01c", date="2026-12-08", type="RS", w=1),
                dict(season=S, team="SAC", coach="woodsmi01c", date="2026-12-09", type="PI", w=1)]     # play-in: not a stretch game
        return out

    def test_recounted_from_the_games(self):
        reg = [ten("SAC", "chrisdo01c", "2026-10-21", "2026-12-06", g=4, w=1, confirmed=False, order=0, acting_for=None, note="n", source="s"),
               dict(ten("SAC", "chrisdo01c", "2025-10-21", "2026-04-12", g=82, w=30), season="2025-26")]
        got = B.live_tenures(reg, {S: {"rows": self.rows()}}, {S})
        old = [t for t in got if t["season"] == "2025-26"]
        self.assertEqual(old, [reg[1]])                                      # a finished season is the registry's
        cur = {t["coach"]: t for t in got if t["season"] == S}
        self.assertEqual({k: (t["g"], t["w"], t["l"], t["first"], t["last"]) for k, t in cur.items()},
                         {"chrisdo01c": (3, 1, 2, "2026-10-21", "2026-12-02"), "woodsmi01c": (2, 1, 1, "2026-12-06", "2026-12-08")})
        self.assertEqual((cur["chrisdo01c"]["confirmed"], cur["chrisdo01c"]["note"], cur["chrisdo01c"]["source"]), (False, "n", "s"))
        self.assertEqual((cur["chrisdo01c"]["order"], cur["woodsmi01c"]["order"]), (0, 1))


class Gates(unittest.TestCase):
    def public(self, d, tenures, games, pages=()):
        os.makedirs(os.path.join(d, "bcs", "data", "games"))
        json.dump(dict(tenures=tenures), open(os.path.join(d, "bcs", "data", "coaches.json"), "w"))
        cols = ["date", "team", "type"]
        with gzip.open(os.path.join(d, "bcs", "data", "games", f"{S}.json.gz"), "wt") as fh:
            json.dump(dict(columns=cols, rows=[[d_, t, "RS"] for t, d_ in games]), fh)

    def test_moves_check(self):
        games = [("SAC", x) for x in ("2026-10-21", "2026-12-02", "2026-12-06")]
        with tempfile.TemporaryDirectory() as d:
            self.public(d, [ten("SAC", "chrisdo01c", "2026-10-21", "2026-12-06")], games)
            bad = R.moves_check(d, S, MOVES)
        self.assertEqual(len(bad), 1)
        self.assertIn("SAC woodsmi01c", bad[0])
        with tempfile.TemporaryDirectory() as d:
            self.public(d, [ten("SAC", "chrisdo01c", "2026-10-21", "2026-12-02"), ten("SAC", "woodsmi01c", "2026-12-06", "2026-12-06")], games)
            self.assertEqual(R.moves_check(d, S, MOVES), [])


class StrayChallenge(unittest.TestCase):
    """B120: ESPN logged the Rockets' 3rd-quarter challenge result again after the end of the 3rd, stamped period 1
    (HOU-MIL, Dec 16 2026, 401910128): a third Rockets challenge, and the standing check stopped every refresh."""

    def test_one_copy(self):
        import gamefile as GF
        g = json.loads(gzip.decompress(open(os.path.join(HERE, "fixtures", "espn", "401910128.json.gz"), "rb").read()))
        ch = [(c["team"], c["per"], c["clock"], c["result"]) for c in GF.game(g)["challenges"]]
        self.assertEqual(ch, [("HOU", 3, 148.0, "overturned"), ("HOU", 4, 365.0, "supported")])
        self.assertTrue(all("seq" not in c for c in GF.game(g)["challenges"]))


class SettledBox(unittest.TestCase):
    """B74: this cache took a game the moment it was final and never pulled it again, so Brooklyn's 115 for 114 (Nov 4
    2026, 401909925) and Utah's 106 for 108 (Nov 11, 401909973) stayed on the coaching pages. Basketball Savant's copy,
    taken once ESPN's box settled, had 114 and 108 (AP: Nets 114-104, Magic 123-108)."""

    def setUp(self):
        import espn_games as G
        self.G = G
        self.tmp = tempfile.mkdtemp()
        self.mine, self.ref = os.path.join(self.tmp, "bcs"), os.path.join(self.tmp, "savant")
        good = json.loads(gzip.decompress(open(os.path.join(HERE, "fixtures", "espn", "401910128.json.gz"), "rb").read()))
        self.good = good
        bad = json.loads(json.dumps(good))
        next(p for p in bad["players"] if p["team"] == "HOU" and (p.get("pts") or 0) > 0)["pts"] += 1
        for root, g in ((self.mine, bad), (self.ref, good)):
            os.makedirs(os.path.join(root, S, "games"))
            with gzip.open(os.path.join(root, S, "games", "401910128.json.gz"), "wt") as fh:
                json.dump(g, fh)
        open(os.path.join(self.mine, S, "games", "VERSION"), "w").write(G.CACHE_VERSION)   # else cache_dir empties it
        self.old_root = G.CACHE_ROOT
        G.CACHE_ROOT = self.mine

    def tearDown(self):
        self.G.CACHE_ROOT = self.old_root

    def test_found_and_fetched_again(self):
        G = self.G
        (gid, here, there), = G.unsettled(S, ["401910128", "401999999"], self.ref)
        self.assertEqual((gid, here["HOU"] - there["HOU"]), ("401910128", 1))
        self.assertEqual(G.unsettled(S, ["401910128"], ""), [])              # off the cloud: nothing to compare with
        got = []
        old = (G.season_events, G.S._get, G.S.normalize, G.extras)
        G.season_events = lambda season, log=print: [("401910128", "2026-12-16", "STATUS_FINAL", 2)]
        G.S._get = lambda url: got.append(url) or {}
        G.S.normalize = lambda raw, g, day: json.loads(json.dumps(self.good))
        G.extras = lambda raw: {}
        try:
            G.fetch(S, workers=1, log=lambda *a: None, ref_root=self.ref)
        finally:
            G.season_events, G.S._get, G.S.normalize, G.extras = old
        self.assertEqual(len(got), 1)                                       # pulled again, not left as it was
        self.assertTrue(os.path.exists(os.path.join(self.mine, S, "games", "401910128.json.gz")))
        self.assertEqual(G.unsettled(S, ["401910128"], self.ref), [])

    def test_gate(self):
        tab = os.path.join(self.tmp, "games.json.gz")
        box = self.G.box_points(self.good)
        for off, want in ((0, 0), (1, 1)):
            rows = [["401910128", t, v + (off if t == "HOU" else 0)] for t, v in box.items()]
            open(tab, "wb").write(gzip.compress(json.dumps({"columns": ["gid", "team", "pts"], "rows": rows}).encode()))
            problems, n = R.finals_check(tab, S, self.ref)
            self.assertEqual((len(problems), n), (want, 1), problems)


if __name__ == "__main__":
    unittest.main(verbosity=1)
