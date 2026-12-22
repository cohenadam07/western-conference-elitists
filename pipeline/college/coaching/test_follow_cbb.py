"""The coaching pages follow CBB Savant's own rules (B350, Dec 2026): D1 games only where a stat says so (B311),
conference records from ESPN's standings (B319), LIU's two ESPN ids (B331) and the finals ESPN's day list leaves out
(B332). Made-up games run through the real functions; each case that is a real game says so."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import cts as CT  # noqa: E402
import espn_cbb as E  # noqa: E402
import games as GM  # noqa: E402

BOX = dict(pts=70.0, fgm=25.0, fga=60.0, fg3m=5.0, fg3a=15.0, ftm=15.0, fta=20.0, oreb=10.0, dreb=25.0, ast=12.0, tov=10.0, stl=5.0, blk=2.0, pf=15.0)


def game(gid, date, home, away, hs, as_, poss=(), non_d1=(), conf=0, stype=2, note="", neutral=False, pbp_ok=True, no_box=None):
    side = lambda t, a, b: dict(pts=a, opp_pts=b, poss=70.0, opp_poss=70.0, poss_g=70.0, box=dict.fromkeys(BOX, 0.0) if t == no_box else dict(BOX), pbp={})  # noqa: E731
    return dict(gid=gid, date=date, home=home, away=away, hs=hs, as_=as_, neutral=neutral, conf=conf, stype=stype, note=note, line=None, non_d1=list(non_d1), ot=0,
                pbp_ok=pbp_ok, media=[1], to=[], ch=[], poss=list(poss), team={home: side(home, hs, as_), away: side(away, as_, hs)},
                players=[[f"{t}-star", t, 2000, 33.0, 1] for t in (home, away) if t != no_box])


def trip(kind, pts, ato=0, caller=0, clutch=0):
    return [1, 1, 600, 585, kind, ato, caller, pts, 0, clutch, 0, 590, "fga"]


def season(G, rosters=None, **more):
    who = {g["gid"]: {g["home"]: "coach-" + g["home"], g["away"]: "coach-" + g["away"]} for g in G}
    nets = {t: dict(net=0.0, adjo=100.0, adjd=100.0, tempo=70.0) for g in G for t in (g["home"], g["away"]) if t not in g["non_d1"]}
    C = dict(games=G, who=who, nets=nets, margin=(11.0, 3.0, 0.95), spread_slope=0.15, expect={}, rosters=rosters or {}, lines={}, by_date={}, spend={}, res_b=None, **more)
    return CT.season("2017-18", C)[0]


class D1Games(unittest.TestCase):
    """B311: ten trips of each kind worth 1 against a D1 team, five worth 2 against one that is not."""

    def test_the_shared_stats_leave_out_the_non_d1_game(self):
        def trips(n, pts):
            return [trip(k, pts) for k in ("steal", "dreb", "made") for _ in range(n)] + [trip("other", pts, 2, 1, 1) for _ in range(n)] + [[0] + trip("other", 0, clutch=1)[1:]]
        v = season([game("1", "2017-11-20", "A", "B", 70, 60, trips(10, 1)), game("2", "2017-11-10", "A", "X", 90, 40, trips(5, 2), non_d1=["X"])])[("A", "coach-A")]["values"]
        self.assertEqual({k: v[k] for k in ("ppp_stl", "ppp_dreb", "ppp_made", "ato")}, {k: [1.0, 10] for k in ("ppp_stl", "ppp_dreb", "ppp_made", "ato")})
        self.assertEqual(v["clutch_net"], [100.0, 11])
        self.assertEqual(v["ato_vs"], [0.0, 10])
        self.assertEqual(v["winpct"], [100.0, 2])                                         # the record keeps every game


if __name__ == "__main__":
    unittest.main(verbosity=1)
