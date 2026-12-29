"""
next_data.py: what CBB Savant's "next" pages are made from, read off the committed public files (next_refresh.py, next_freeze.py).

Every table here is the same as its Data Room copy (checked Dec 29 2026, row by row, for three seasons), so a nightly run
downloads nothing but the schedule.
"""
import functools
import gzip
import json
import os
import sys

for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):          # threads that wait on each other took minutes on a busy machine
    os.environ.setdefault(_k, "1")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402
import forecast as F  # noqa: E402

NOW = os.environ.get("CBB_SEASON") or C.CURRENT
SEASONS = [s for s in C.SEASONS if s <= NOW]
OUT = os.path.join(F.PUBLIC, "cbb", "next")
FROZEN = os.path.join(HERE, "seed", "next")
BOX = F.BOX
rd, before = F.rd, F.before


def year(s):
    return int(s[:4])


def frame(*p):
    d = rd(*p)
    return pd.DataFrame(d["rows"], columns=d["cols"])


@functools.lru_cache(None)
def players(season, kind="a"):
    """One row a player: his bio and every stat (adjusted where there is one; kind="r": raw). S_*: samples."""
    d = rd("cbb", "s", season)
    o = pd.DataFrame(d["players"], columns=d["cols"]).assign(season=season)
    x = {k: v.get(kind) or v["r"] for k, v in d["values"].items()}
    x.update({"S_" + k: v for k, v in d["samples"].items()})
    o = pd.concat([o, pd.DataFrame(x)], axis=1)
    return o.assign(id=o.id.astype(str), team=o.team.astype(str))


@functools.lru_cache(None)
def teams(season):
    t = pd.DataFrame(rd("cbb", "teams", season)["teams"]).assign(season=season)
    return t.assign(id=t.id.astype(str))


@functools.lru_cache(3)
def logs(season):
    """One row a man a game he played in, under the Data Room's names."""
    d = F.logs(season).rename(columns=dict(team="team_id", pid="player_id", opp="opponent_id")).drop(columns="md")
    return d.assign(date=pd.to_datetime(d.date), opponent_id=d.opponent_id.astype(str), season=season)


@functools.lru_cache(None)
def games(season):
    """D1 against D1, a row a game: m the home margin, hc and ac the two leagues."""
    g = frame("cbb", "games", season)
    g = g[g.non_d1 == 0].copy()
    for c in ("gid", "home", "away"):
        g[c] = g[c].astype(str)
    c = league(season)
    g["date"], g["m"], g["hc"], g["ac"] = pd.to_datetime(g.date), g.home_pts - g.away_pts, g.home.map(c), g.away.map(c)
    return g.sort_values(["date", "gid"]).reset_index(drop=True)


def league(season):
    t = teams(season)
    return dict(zip(t.id, t.conf.astype(str)))


def pack(doc):
    """The bytes of a page file: the same document is always the same bytes."""
    return gzip.compress(json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(), 9, mtime=0)


def load(path):
    with gzip.open(path) as f:
        return json.loads(f.read())


@functools.lru_cache(None)
def frozen(name):
    """What finished seasons taught (next_freeze.py). It names the season it is for, and serves no other."""
    p = os.path.join(FROZEN, name + ".json.gz")
    if not os.path.exists(p):
        raise SystemExit(f"next: {name} has not been frozen. Run next_freeze.py {NOW}")
    d = load(p)
    if d["season"] != NOW:
        raise SystemExit(f"next: the frozen {name} is {d['season']}'s. Run next_freeze.py {NOW} and commit seed/next/")
    return d


def num(v, k=1):
    """A rounded float, or None for what is not known."""
    return None if v is None or not np.isfinite(float(v)) else round(float(v), k)
