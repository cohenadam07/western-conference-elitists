"""test_b310_b321.py — the CBB Savant bugs of Dec 22 2026 (B310 to B321).

    python3 -W ignore pipeline/college/test_b310_b321.py

No network and no season tables. Small made-up games run through the real functions, and a few real box scores written
out where the case is one ESPN game; each test says which.
"""
import contextlib
import datetime as dt
import gzip
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(HERE, "..", "..", "public")
sys.path.insert(0, HERE)
import aggregate as A  # noqa: E402
import build as B  # noqa: E402
import confrec as CR  # noqa: E402
import context as CX  # noqa: E402
import espn_cbb as E  # noqa: E402
import normalize as N  # noqa: E402
import season as SZ  # noqa: E402


def gz(path):
    return json.loads(gzip.decompress(open(path + ".gz", "rb").read()))


# ---------------------------------------------------------------- play context: made-up games, the real build
def poss(gid, team, n, pts, kind="dreb", pbp_ok=1, **over):
    """n possessions of `team`, each worth `pts`, all in transition (first action 4 seconds in)."""
    row = dict(gid=gid, lineup_ok=0, team=team, period=1, start=600.0, end=590.0, kind=kind, ato=0, pts=pts, g=0, clutch=0, margin=0,
               five=[], dfive=[], first=596.0, first_kind="fga", ato_by=0, tv=1, pbp_ok=pbp_ok)
    return [dict(row, **over) for _ in range(n)]


def shot(gid, team, opp, eid, n, made=1):
    return [dict(gid=gid, team=team, opp=opp, eid=eid, x=25.0, y=5.0, made=made, three=0, g=0, clutch=0, ato=0, ato_by=0, tv=1, t_in=5.0) for _ in range(n)]


def context(shots, plog, games):
    """context.build over these rows -> a reader of the files it wrote."""
    out = tempfile.mkdtemp()
    G = pd.DataFrame([dict(gid=g, date=d, home=h, away=a, non_d1=n, pbp_ok=ok) for g, d, h, a, n, ok in games])
    os.makedirs(os.path.join(out, "cbb", "teams"))
    with gzip.open(os.path.join(out, "cbb", "teams", "2026-27.json.gz"), "wt") as fh:
        json.dump({"teams": [{"id": "A"}, {"id": "B"}]}, fh)
    with mock.patch.object(CX, "load", lambda s: (pd.DataFrame(shots), pd.DataFrame(plog), [], G)), mock.patch.object(CX, "left_out", lambda *a: None):
        CX.build("2026-27", out, log=lambda m: None)
    return lambda *p: gz(os.path.join(out, "cbb", *p))


class B318(unittest.TestCase):
    """The charts take shots only from games whose play-by-play passed."""

    def setUp(self):
        self.read = context(shot("ok", "A", "B", "king", 10) + shot("twice", "A", "B", "king", 29) + shot("ok", "B", "A", "foe", 4),
                            poss("ok", "A", 20, 1) + poss("ok", "B", 20, 1),
                            [("ok", "2026-11-10", "A", "B", 0, True), ("twice", "2026-11-14", "A", "B", 0, False)])

    def test_a_failed_game_s_shots_are_in_no_chart(self):
        d = self.read("ctx", "2026-27", "A.json")
        self.assertEqual(d["players"]["king"]["fga"], 10)                 # 39 before
        self.assertEqual(sum(b[2] for b in d["players"]["king"]["shots"]), 10)
        self.assertEqual(sum(b[2] for b in d["shots"]["own"]), 10)
        self.assertEqual(sum(v[0] for v in d["clock"]["own"].values()), 10)
        self.assertEqual(sum(b[2] for b in self.read("ctx", "2026-27", "B.json")["shots"]["opp"]), 10)

    def test_nor_in_the_d1_average(self):
        self.assertEqual(sum(b[2] for b in self.read("ctx", "2026-27", "league.json")["bins"]), 14)


class B311(unittest.TestCase):
    """"D1 games" on the play context card means D1 games; the Data Room's possessions keep every game."""

    def setUp(self):
        # A: 10 trips worth 1 against B, and 5 worth 2 against a team that is not D1
        self.read = context(shot("d1", "A", "B", "man", 10, 0) + shot("non", "A", "X", "man", 5),
                            poss("d1", "A", 10, 1) + poss("d1", "B", 10, 1) + poss("non", "A", 5, 2, clutch=1) + poss("non", "X", 5, 0),
                            [("d1", "2026-11-20", "A", "B", 0, True), ("non", "2026-11-10", "A", "X", 1, True)])

    def test_the_card_counts_d1_games(self):
        d = self.read("ctx", "2026-27", "A.json")
        self.assertEqual(d["poss"], [10, 10, 10, 10])
        self.assertEqual(d["transition"]["own"], [10, 10, 10])            # 1.00 a trip; 15 and 20, 1.33, before
        self.assertEqual(d["starts"]["own"]["dreb"], [10, 10])
        self.assertEqual(d["clutch"], {"own": [0, 0], "opp": [0, 0], "games": 0})
        self.assertEqual(d["players"]["man"]["fga"], 10)
        self.assertEqual(sum(b[2] for b in d["shots"]["own"]), 10)

    def test_the_league_is_its_teams(self):
        L = self.read("ctx", "2026-27", "league.json")
        self.assertEqual((L["poss"], L["scope"]), ([20, 20], "d1"))
        self.assertEqual(sum(b[2] for b in L["bins"]), 10)

    def test_the_data_room_keeps_every_game(self):
        rows = self.read("pos", "2026-27", "A.json")["rows"]
        self.assertEqual((len(rows), {r[2] for r in rows}), (15, {"B", "X"}))


# ---------------------------------------------------------------- conference records: made-up games
def games(*rows):
    """(gid, date, home, away, home points, away points[, note, neutral, season type]) -> the season's games table."""
    out = []
    for r in rows:
        gid, date, h, a, hs, as_, note, neutral, st = (list(r) + ["", False, 2])[:9] if len(r) == 6 else r
        out.append(dict(gid=gid, date=date, home=h, away=a, hs=hs, as_=as_, note=note, neutral=neutral, stype=st, non_d1=0, confgame=True))
    return pd.DataFrame(out)


class B319(unittest.TestCase):
    """The conference record is ESPN's standings', and only games the standings count are conference games."""

    # A and B met in Maui in November, then home and away, then in the conference tournament, then in the NIT
    G = games(("maui", "2024-11-27", "A", "B", 80, 70, "The Maui Invitational - 5th Place Game", True, 2),
              ("one", "2025-01-10", "A", "B", 80, 70), ("two", "2025-02-10", "B", "A", 80, 70),
              ("ct", "2025-03-14", "A", "B", 80, 70, "Big 12 Men's Basketball Championship - Quarterfinal", True, 2),
              ("nit", "2025-03-20", "A", "B", 80, 70, "NIT - First Round", True, 3))
    REC = {"A": [1, 1], "B": [1, 1]}

    def test_each_game_is_what_the_standings_say(self):
        self.assertEqual(CR.kinds(self.G, self.REC), {"maui": 0, "one": 1, "two": 1, "ct": 2, "nit": 0})

    def test_a_november_league_game_the_standings_count_stays(self):
        self.assertEqual(CR.kinds(self.G, {"A": [2, 1], "B": [1, 2]})["maui"], 1)

    def test_before_league_play_nobody_has_a_record(self):
        self.assertEqual(CR.kinds(self.G.iloc[:1], {"A": [0, 0], "B": [0, 0]}), {"maui": 0})

    def test_without_standings_a_named_neutral_event_is_still_out(self):
        self.assertEqual(CR.kinds(self.G, {}), {"maui": 0, "one": 1, "two": 1, "ct": 2, "nit": 0})

    def test_the_gate(self):
        k = CR.kinds(self.G, self.REC)
        self.assertEqual(CR.disagree(self.G, k, self.REC, False), [])
        self.assertEqual(CR.disagree(self.G, k, {"A": [2, 1], "B": [1, 1]}, False), [("A", "1-1", "2-1")])
        self.assertEqual(CR.disagree(self.G, k, {"A": [2, 1], "B": [1, 1]}, True), [])        # one night behind
        self.assertEqual(len(CR.disagree(self.G, k, {"A": [9, 1], "B": [1, 9]}, True)), 2)

    # X, the newcomer the standings leave out, beats A before A and B play twice: counted, A has one loss too many and
    # B one game too many, and the real A-B games went (UC Santa Barbara v Cal State Fullerton, Jan 2021)
    LEFT = games(("a1", "2021-01-01", "A", "B", 81, 63), ("a2", "2021-01-02", "A", "B", 65, 61),
                 *[(f"x{i}", f"2021-01-{10 + i}", *(("A", "X") if i % 2 else ("X", "B")), 70, 60) for i in range(6)])

    def test_a_team_the_standings_leave_out_judges_nobody(self):
        for rec in ({"A": [2, 0], "B": [0, 2]}, {"A": [2, 0], "B": [0, 2], "X": [0, 0]}):      # not listed; listed 0-0
            k = CR.kinds(self.LEFT, rec)
            self.assertEqual(set(k.values()), {1}, rec)
            self.assertEqual(CR.disagree(self.LEFT, k, rec, False), [])
            self.assertEqual(CR.shown(self.LEFT, k, rec), {"A": [2, 0], "B": [0, 2]})

    def test_a_team_waiting_for_its_first_league_game_is_not_left_out(self):
        rec = {"A": [0, 0], "B": [0, 0], "X": [0, 0]}
        G = self.LEFT.iloc[:3]                                                                 # three games at an event
        k = CR.kinds(G, rec)
        self.assertEqual(set(k.values()), {0})
        self.assertEqual(CR.shown(G, k, rec), rec)

    def test_the_real_seasons_on_the_site(self):
        """As built: UC San Diego's opponents keep their games, and every record adds up where ESPN's does."""
        for s, n in (("2020-21", 14), ("2021-22", 18)):
            d = json.loads(gzip.open(os.path.join(PUBLIC, "cbb", "games", f"{s}.json.gz")).read())
            rows = [dict(zip(d["cols"], r)) for r in d["rows"]]
            self.assertEqual(sum(r["conf_game"] == 1 and "28" in (r["home"], r["away"]) for r in rows), n, s)
            kind = {r["gid"]: r["conf_game"] for r in rows}
            for gid in {"2020-21": ("401252695", "401252700", "401252725"),
                        "2021-22": ("401373649", "401373668", "401373678", "401373682")}[s]:
                self.assertEqual(kind[gid], 1, gid)
            t = next(t for t in json.loads(gzip.open(os.path.join(PUBLIC, "cbb", "teams", f"{s}.json.gz")).read())["teams"] if t["id"] == "28")
            self.assertEqual((t["cw"], t["cl"]), (None, None), s)

    def test_the_standings_are_read_at_every_depth(self):
        def e(t, s):
            return {"team": {"id": t}, "stats": [{"type": "total", "summary": "35-4"}, {"type": "vsconf", "summary": s}]}
        self.assertEqual(CR.parse({"children": [{"id": "2", "standings": {"entries": [e("150", "19-1")]}},
                                                {"id": "14", "children": [{"id": "9", "standings": {"entries": [e("93", "12-6")]}}]}]}), {"150": [19, 1], "93": [12, 6]})

    def test_the_finished_seasons_on_file(self):
        import config as C
        for s in C.SEASONS:
            if s != C.CURRENT:
                self.assertGreater(len(CR.records(s)), 340, s)
        self.assertEqual(CR.records("2024-25")["150"], [19, 1])        # Duke, real: 22-1 on the page before
        self.assertEqual(CR.records("2025-26")["150"], [17, 1])        # real: 20-1 before

    def test_an_old_copy_is_not_a_record(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2099-00"))
        for hours, want in ((1, {"A": [1, 1]}), (CR.MAX_AGE_H + 1, {})):
            with open(os.path.join(d, "2099-00", "standings.json"), "w") as fh:
                json.dump({"fetched": time.time() - 3600 * hours, "teams": {"A": [1, 1]}}, fh)
            with mock.patch.object(CR.E, "ROOT", d):
                self.assertEqual(CR.records("2099-00", log=lambda m: None), want)

    def test_a_failed_ask_keeps_the_last_copy(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(CR.E, "ROOT", d), mock.patch.object(CR.E, "get", lambda u: {"children": []}):
            self.assertFalse(CR.refresh("2099-00", log=lambda m: None))
        self.assertFalse(os.path.exists(os.path.join(d, "2099-00", "standings.json")))

    def test_the_team_table_prints_it(self):
        T = pd.DataFrame([dict(gid=r.gid, team=t, opp=o, home=t == r.home, pts=p, opp_pts=q, ot=0, **{"b_" + k: 10.0 for k in ("fga", "oreb", "tov", "fta", "fgm", "fg3m", "dreb")})
                          for r in self.G.itertuples() for t, o, p, q in ((r.home, r.away, r.hs, r.as_), (r.away, r.home, r.as_, r.hs))])
        v = dict(adjo=100.0, adjd=100.0, net=0.0, tempo=68.0)
        rat, ids = {"teams": {"A": v, "B": v, "C": v}}, {"teams": {}}
        with mock.patch.object(B.C, "BOX_TIER", ["test"]):
            rows = {r["id"]: r for r in B.team_rows("test", self.G, T, ids, rat, None, {}, {}, {"A": [1, 1]})}
        self.assertEqual((rows["A"]["cw"], rows["A"]["cl"], rows["A"]["w"], rows["A"]["l"]), (1, 1, 4, 1))      # 4-1 in conference before
        self.assertEqual((rows["B"]["cw"], rows["B"]["cl"]), (None, None))                                      # not in the standings: not tracked



# ---------------------------------------------------------------- a made-up season on disk, through frame() and team_files()
def line(gid, team, eid, mins, pts=0, sec=0.0):
    d = dict(gid=gid, eid=eid, team=team, sec=sec, min=float(mins), starter=True, pos_o=0, pos_d=0, pos_og=0, pos_dg=0)
    d.update({"b_" + k: 0.0 for k in A.BOX})
    d.update({x + k: 0.0 for x in ("c_", "g_") for k in A.PBPK})
    d.update({"g_" + k: 0.0 for k in A.BOX})
    d["b_pts"], d["b_fgm"], d["b_fga"] = float(pts), pts / 2.0, float(pts)
    return d


@contextlib.contextmanager
def season_on_disk(sched, lines, box_tier=()):
    """sched: (gid, date, home, away, home points, away points, box_ok). Teams are D1; the first two are in the team table."""
    tmp = tempfile.mkdtemp()
    d = os.path.join(tmp, "rebuilt", "test")
    os.makedirs(d)
    G = pd.DataFrame([dict(gid=g, date=dt, home=h, away=a, hs=hs, as_=as_, neutral=False, confgame=False, stype=2, note="", pbp_ok=False, lineup_ok=False,
                           non_d1=0, box_ok=ok, ot=0) for g, dt, h, a, hs, as_, ok in sched])
    T = pd.DataFrame([dict(gid=g, team=t, opp=o, home=t == h, pts=p, opp_pts=q, poss=0.0, poss_g=0.0, ot=0, **{"b_" + k: 20.0 for k in A.BOX})
                      for g, dt, h, a, hs, as_, ok in sched for t, o, p, q in ((h, a, hs, as_), (a, h, as_, hs))])
    G.to_pickle(os.path.join(d, "games.pkl"))
    T.to_pickle(os.path.join(d, "tg.pkl"))
    pd.DataFrame(lines).to_pickle(os.path.join(d, "pg.pkl"))
    os.makedirs(os.path.join(tmp, "tmp-teams"))
    with open(os.path.join(tmp, "tmp-teams", "test.json"), "w") as fh:
        json.dump({t: {"rank": i + 1} for i, t in enumerate(sorted(set(G.home) | set(G.away)))}, fh)
    with mock.patch.object(B.SZ, "OUT", os.path.join(tmp, "rebuilt")), mock.patch.object(B, "HOME", tmp), mock.patch.object(A, "BOX_TIER", list(box_tier)), mock.patch.object(B.C, "BOX_TIER", list(box_tier)):
        yield tmp


def team_file(tmp, team):
    f = A.frame("test", untimed=True)
    ctx = dict(pg=f, d=f[f.timed & (f.non_d1 == 0)], ids={"teams": {}, "names": {}}, ident={}, pos={}, lg3=None, lgft=None, conf_kind=pd.Series(0, index=f.gid.unique()))
    B.team_files("test", "now", ctx, os.path.join(tmp, "public"), lambda m: None)
    return gz(os.path.join(tmp, "public", "cbb", "t", "test", f"{team}.json"))


class B314(unittest.TestCase):
    """A line ESPN lists with 0 minutes is in the game log, and in no rate."""

    SCHED = [("g1", "2021-03-10", "A", "B", 12, 6, True), ("g2", "2021-03-28", "A", "B", 10, 4, True)]
    # g1: a man with 2 points in 0 listed minutes beside a timed teammate. g2: ESPN lists 0 minutes for all of A
    LINES = [line("g1", "A", "star", 40, 10), line("g1", "A", "brief", 0, 2), line("g1", "A", "bench", 0, 0), line("g1", "B", "foe", 40, 6),
             line("g2", "A", "star", 0, 8), line("g2", "A", "brief", 0, 2), line("g2", "B", "foe", 40, 4)]

    def file(self):
        with season_on_disk(self.SCHED, self.LINES, ["test"]) as tmp:
            return team_file(tmp, "A")

    def test_every_point_is_in_the_log(self):
        d = self.file()
        ids = [r[0] for r in d["roster"]]
        pts = {ids[int(i)]: [(g[0], g[7], g[8]) for g in rows] for i, rows in d["log"].items()}
        # minutes: as ESPN lists them, and none (not tracked, never 0) where it lists none for the team
        self.assertEqual(pts, {"star": [("g1", 40, 10), ("g2", None, 8)], "brief": [("g1", 0, 2), ("g2", None, 2)]})
        self.assertEqual({r[0]: r[4] for r in d["roster"]}, {"star": 40, "brief": 0})

    def test_nobody_s_minutes_are_made_up_where_the_team_has_none(self):
        with season_on_disk(self.SCHED[1:], self.LINES[4:], ["test"]) as tmp:
            self.assertEqual({r[4] for r in team_file(tmp, "A")["roster"]}, {None})

    def test_the_rates_take_only_lines_with_time(self):
        with season_on_disk(self.SCHED, self.LINES, ["test"]):
            f = A.frame("test")
            self.assertEqual(sorted(zip(f.gid, f.eid)), [("g1", "foe"), ("g1", "star"), ("g2", "foe")])
            e = A.frame("test", untimed=True)
            self.assertEqual(sorted(zip(e.gid[~e.timed], e.eid[~e.timed])), [("g1", "brief"), ("g2", "brief"), ("g2", "star")])



class B321(unittest.TestCase):
    """Results list every game, and the file says how many have player lines."""

    # A's second game fails the box check (a man ESPN deleted); C's only game does, so C has no player line at all
    SCHED = [("g1", "2019-01-05", "A", "B", 10, 6, True), ("g2", "2019-01-09", "B", "A", 70, 72, False), ("g3", "2019-01-12", "C", "A", 60, 50, False)]
    LINES = [line("g1", "A", "star", 40, 10), line("g1", "B", "foe", 40, 6), line("g2", "A", "star", 40, 30), line("g3", "C", "lost", 40, 9)]

    def test_all_the_games(self):
        with season_on_disk(self.SCHED, self.LINES, ["test"]) as tmp:
            d = team_file(tmp, "A")
            self.assertEqual([r[:9] for r in d["results"]], [["g1", "2019-01-05", "B", 1, 0, 10, 6, 0, 0], ["g2", "2019-01-09", "B", 0, 0, 72, 70, 0, 0],
                                                             ["g3", "2019-01-12", "C", 0, 0, 50, 60, 0, 0]])          # one game before
            self.assertEqual(d["box_games"], [1, 3])
            self.assertEqual([len(v) for v in d["log"].values()], [1])       # nobody's missing game is filled in

    def test_a_team_with_no_player_line_has_a_page(self):
        with season_on_disk(self.SCHED, self.LINES, ["test"]) as tmp:
            d = team_file(tmp, "C")
            self.assertEqual((len(d["results"]), d["roster"], d["log"], d["box_games"]), (1, [], {}, [0, 1]))

    def test_a_full_season_is_not_short(self):
        with season_on_disk(self.SCHED[:1], self.LINES[:2]) as tmp:
            self.assertEqual(team_file(tmp, "A")["box_games"], [1, 1])



# ---------------------------------------------------------------- a made-up ESPN summary
KEYS = ["minutes", "points", "fieldGoalsMade-fieldGoalsAttempted", "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "freeThrowsMade-freeThrowsAttempted",
        "rebounds", "assists", "turnovers", "steals", "blocks", "offensiveRebounds", "defensiveRebounds", "fouls"]


def athlete(eid, name, mins=None, pts=0, fg="0-0"):
    a = {"athlete": {"id": eid, "displayName": name}, "didNotPlay": mins is None}
    return dict(a, stats=[] if mins is None else [str(mins), str(pts), fg, "0-0", "0-0"] + ["0"] * 8)


def summary(home, away, box, plays=(), totals=None):
    """home and away: (team id, points). box: {team id: [athlete()]}. totals: {team id: (points, "fgm-fga")}."""
    side = lambda t, w: {"homeAway": w, "score": str(t[1]), "team": {"id": t[0], "displayName": "Team " + t[0], "location": "Team " + t[0]}}  # noqa: E731
    tot = lambda t: ["", str((totals or {})[t][0]), (totals or {})[t][1], "0-0", "0-0"] + ["0"] * 8 if t in (totals or {}) else []  # noqa: E731
    return {"header": {"competitions": [{"neutralSite": False, "conferenceCompetition": False, "competitors": [side(home, "home"), side(away, "away")]}]},
            "boxscore": {"players": [{"team": {"id": t}, "statistics": [{"keys": KEYS, "totals": tot(t), "athletes": men}]} for t, men in box.items()]},
            "plays": [{"id": str(i), "sequenceNumber": str(i), "type": {"id": tid}, "text": tx, "period": {"number": 1}, "clock": {"displayValue": "10:00"}, "team": {"id": t},
                       "homeScore": 0, "awayScore": 0, "scoringPlay": "makes" in tx, "shootingPlay": True, "scoreValue": 2, "pointsAttempted": 2,
                       "participants": [{"athlete": {"id": e}}]} for i, (tid, t, e, tx) in enumerate(plays)]}


def event(gid, date, home, away, conf=("4", "8")):
    return {"id": gid, "date": date, "stype": 2, "note": "", "tourn": None, "teams": [{"id": home, "conf": conf[0]}, {"id": away, "conf": conf[1]}]}


class B310(unittest.TestCase):
    """ESPN lists a man as "did not play" and its own play-by-play has him scoring (RJ Luis Jr., LSU 401917982)."""

    PLAYS = [("558", "A", "2", "Sam Out makes jumper"), ("558", "A", "2", "Sam Out makes jumper"), ("558", "A", "2", "Sam Out misses jumper"), ("558", "A", "1", "Joe In makes jumper")]

    def men(self, team_pts, shots="1-1"):
        s = summary(("A", 14), ("B", 9), {"A": [athlete("1", "Joe In", 185, 10, "5-9"), athlete("2", "Sam Out"), athlete("3", "Bench Man")], "B": [athlete("4", "Foe", 200, 9, "4-9")]},
                    self.PLAYS, {"A": (team_pts, shots), "B": (9, "4-9")})
        return {p["eid"]: (p["dnp"], p["min"], p["pts"], p["fgm"], p["fga"]) for p in N.normalize(s, "g", event("g", "2026-11-18", "A", "B"), "2099-00")["players"]}

    def test_he_gets_the_line_the_play_by_play_has(self):
        # the team's shooting totals leave him out as LSU's did, its points do not
        m = self.men(14, "5-9")
        self.assertEqual(m["2"], (False, 15.0, 4.0, 2.0, 3.0))          # (True, 0, 0, 0, 0) before
        self.assertEqual(m["3"], (True, 0.0, 0.0, 0.0, 0.0))            # no shot of his: he stays out

    def test_nothing_is_filled_when_the_points_do_not_add_up(self):
        for pts in (10, 13, 15):
            self.assertTrue(self.men(pts, "5-9")["2"][0], pts)



class ConfGameFlag(unittest.TestCase):
    def test_espns_flag_stands_alone_in_a_finished_season_and_needs_one_conference_since(self):
        two = [{"conf": "20"}, {"conf": "35"}]
        self.assertTrue(E.conf_game(True, two, "2009-10"))
        self.assertFalse(E.conf_game(False, two, "2009-10"))
        self.assertFalse(E.conf_game(True, two, "2026-27"))
        self.assertFalse(E.conf_game(True, two))
        self.assertTrue(E.conf_game(True, [{"conf": "2"}, {"conf": "2"}], "2026-27"))

    def test_2018_19_keeps_lius_second_id_apart_until_its_boxes_exist(self):
        self.assertNotIn("2018-19", E.TWO_IDS_SEASONS)
        self.assertIn("2017-18", E.TWO_IDS_SEASONS)


class B331(unittest.TestCase):
    """LIU's games under ESPN's second id for it are LIU's."""

    def game(self, season):
        s = summary(("84", 73), ("6446", 72), {"84": [athlete("1", "Joe In", 200, 73, "30-60")]}, [("558", "6446", "9", "Lee You makes jumper")])
        return N.normalize(s, "g", event("g", "2013-11-12", "84", "6446", ("7", None)), season)

    def test_the_game_is_a_d1_game_of_its_own_id(self):
        g = self.game("2013-14")
        self.assertEqual((g["home"], g["away"], g["non_d1"]), ("84", "112358", []))             # away "6446", non-D1, before
        t = g["teams"]["112358"]
        self.assertEqual((t["name"], t["conf"], t["score"], t["side"]), ("Long Island University Sharks", "19", 72, "away"))
        self.assertEqual({p["team"] for p in g["plays"]}, {"112358"})

    def test_not_in_the_seasons_that_hold_both(self):
        for s in ("2010-11", "2019-20"):                       # 2011-12 and 2012-13 joined on Jan 1 2027 (ncaa_box.py)
            self.assertEqual(self.game(s)["non_d1"], ["6446"], s)

    def test_a_game_without_one_team_s_box_is_in_the_record_and_not_the_factors(self):
        G = games(("g1", "2013-11-12", "A", "B", 80, 70), ("g2", "2013-11-20", "A", "B", 80, 70))
        full, none = dict(fga=60.0, oreb=10.0, tov=10.0, fta=20.0, fgm=30.0, fg3m=5.0, dreb=25.0), dict.fromkeys(("fga", "oreb", "tov", "fta", "fgm", "fg3m", "dreb"), 0.0)
        T = pd.DataFrame([dict(gid=g, team=t, opp=o, home=t == "A", pts=p, opp_pts=q, ot=0, **{"b_" + k: v for k, v in (none if (g, t) == ("g2", "B") else full).items()})
                          for g in ("g1", "g2") for t, o, p, q in (("A", "B", 80, 70), ("B", "A", 70, 80))])
        v = dict(adjo=100.0, adjd=100.0, net=0.0, tempo=68.0)
        with mock.patch.object(B.C, "BOX_TIER", ["test"]):
            r = {x["id"]: x for x in B.team_rows("test", G, T, {"teams": {}}, {"teams": {"A": v, "B": v}}, None, {}, {}, {})}["A"]
        self.assertEqual((r["w"], r["l"], r["gp"], r["orb"]), (2, 0, 2, 28.6))                  # 10 of 35; 44.4 with the empty box in it



    # A's own game, then a game whose opponent (LIU) has no line at all, then one whose lines fall short
    SCHED = [("g1", "2014-01-05", "A", "B", 10, 6, True), ("g2", "2014-01-09", "A", "112358", 20, 18, False), ("g3", "2014-01-12", "A", "B", 60, 50, False)]
    LINES = [line("g1", "A", "star", 40, 10), line("g1", "B", "foe", 40, 6), line("g2", "A", "star", 40, 20), line("g3", "A", "star", 40, 60), line("g3", "B", "foe", 40, 9)]

    def test_the_side_espn_has_keeps_its_lines_and_they_count_in_no_rate(self):
        with season_on_disk(self.SCHED, self.LINES, ["test"]) as tmp, mock.patch.object(E, "TWO_IDS_SEASONS", {"test"}):
            d = team_file(tmp, "A")
            self.assertEqual([(g[0], g[8]) for g in d["log"]["0"]], [("g1", 10), ("g2", 20)])       # g2 gone before; g3 fails the check still
            self.assertEqual((d["one_box"], d["box_games"]), (["g2"], [2, 3]))
            self.assertEqual(set(A.frame("test").gid), {"g1"})
            self.assertEqual(team_file(tmp, "112358")["box_games"], [0, 1])

    def test_no_line_is_kept_when_the_side_does_not_add_up_or_outside_those_seasons(self):
        short = [dict(x, b_pts=19.0) if x["gid"] == "g2" else x for x in self.LINES]
        with season_on_disk(self.SCHED, short, ["test"]), mock.patch.object(E, "TWO_IDS_SEASONS", {"test"}):
            self.assertEqual(set(A.frame("test", untimed=True).gid), {"g1"})
        with season_on_disk(self.SCHED, self.LINES, ["test"]):
            self.assertEqual(set(A.frame("test", untimed=True).gid), {"g1"})


class B332(unittest.TestCase):
    """Finals ESPN's scoreboard leaves out are read by id, and a finished season short of its tournaments stops."""

    def cache(self):
        """A made-up 2016-17: every listed game but March 14's ten, whose summaries are on disk."""
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2016-17", "raw"))
        s = summary(("A", 70), ("B", 60), {})
        s["header"].update(season={"year": 2017, "type": 3}, gameNote="NIT - 1ST ROUND")
        s["header"]["competitions"][0].update(date="2017-03-15T01:00Z", tournamentId=21, status={"type": {"name": "STATUS_FINAL"}})
        for gid in E.MISSED["2016-17"]["2017-03-14"]:
            s["header"]["competitions"][0]["tournamentId"] = 22 if gid in ("400946444", "400946453") else 21
            with gzip.open(os.path.join(d, "2016-17", "raw", gid + ".json.gz"), "wt") as fh:
                json.dump(s, fh)
        row = lambda i, t: dict(event(f"x{i}", "2017-03-16", "A", "B"), status=E.FINAL, tourn=t)  # noqa: E731
        return d, {"2017-03-16": [row(i, 22) for i in range(65)] + [row(100 + i, 21) for i in range(23)]}

    def test_the_ten_games_join_the_season_without_a_request(self):
        d, seen = self.cache()
        with mock.patch.object(E, "ROOT", d), mock.patch.object(E, "fetch", side_effect=AssertionError("asked ESPN")):
            self.assertEqual(E.short_of("2016-17", E.finals(seen)), "65 of 67 NCAA tournament games, 23 of 31 NIT games")
            self.assertEqual(E.add_missed("2016-17", seen, lambda m: None, ask=False), 10)
            self.assertEqual(E.add_missed("2016-17", seen, lambda m: None, ask=False), 0)         # once
            self.assertEqual(E.short_of("2016-17", E.finals(seen)), "")
        e = seen["2017-03-14"][0]
        self.assertEqual((e["date"], e["stype"], e["note"], [t["conf"] for t in e["teams"]]), ("2017-03-14", 3, "NIT - 1ST ROUND", ["4", "8"]))

    def test_season_py_stops_on_a_short_season(self):
        d, seen = self.cache()
        for f in os.listdir(os.path.join(d, "2016-17", "raw")):
            os.remove(os.path.join(d, "2016-17", "raw", f))
        with open(os.path.join(d, "2016-17", "days.json"), "w") as fh:
            json.dump(seen, fh)
        with mock.patch.object(E, "ROOT", d), self.assertRaises(SystemExit) as x:
            SZ.run("2016-17", log=lambda m: None)
        self.assertIn("NCAA tournament games", str(x.exception))

    def test_the_season_in_progress_is_not_held_to_it(self):
        self.assertEqual(E.short_of("2026-27", []), "")

    def test_march_asks_for_the_tournament_s_own_list(self):
        asked = []
        got = {"50": {"events": [{"id": "1"}]}, "100": {"events": [{"id": "1"}, {"id": "2"}]}}
        with mock.patch.object(E, "get", lambda u: asked.append(u) or got["100" if "groups=100" in u else "50"]):
            self.assertEqual([e["id"] for e in E.scoreboard(dt.date(2027, 3, 16))["events"]], ["1", "2"])
            got["50"] = {"events": [{"id": "1"}]}
            self.assertEqual(([e["id"] for e in E.scoreboard(dt.date(2026, 12, 21))["events"]], len(asked)), (["1"], 3))


if __name__ == "__main__":
    unittest.main(verbosity=1)
