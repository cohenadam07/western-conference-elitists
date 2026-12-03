"""The prediction log (Adam, Dec 3 2026): every pregame win chance the site publishes, timestamped, so that bowls and
the playoff become a true out-of-sample test.

    python -m pipeline.cfb.predlog append [--dry]   # after a refresh: what the games file now shows for every game
                                                    # not yet played, appended where it changed (the cloud, each run)
    python -m pipeline.cfb.predlog score            # each game's last logged chance before kickoff against the result

What is logged is read back from the file the page loads (public/cfb/games/<season>.json.gz), not recomputed: the
chance with absences (wp_home) and at full strength (wp_home_fs), each side's priced absences, and the run's time.
A row is appended only for a game whose kickoff is still ahead and whose published numbers differ from its last
logged row, so the last row before kickoff is what the page showed at kickoff. The log is committed with each
refresh (data/cfb-predictions/<season>.jsonl): git's history is the timestamp nobody can move.
"""
import gzip
import json
import os
import sys
import pandas as pd
from . import config as C
from .paths import REPO, WORK

LOG_DIR = REPO / "data" / "cfb-predictions"
KEEP = ["wp_home", "wp_home_fs", "h_out_pts", "a_out_pts"]


def published(season):
    d = json.load(gzip.open(REPO / "public" / "cfb" / "games" / f"{season}.json.gz"))
    G = pd.DataFrame(d["rows"], columns=d["cols"])
    for side in ("h", "a"):
        G[f"{side}_out_pts"] = [o[1] if isinstance(o, list) and len(o) > 1 else None for o in G[f"{side}_out"]]
    return G


def _last(path):
    last = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                last[r["gid"]] = r
    return last


def append(dry=False):
    y = C.CURRENT
    G = published(y)
    k = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "date"]).rename(columns={"game_id": "gid", "date": "kickoff"})
    G = G.merge(k, on="gid", how="left")
    now = pd.Timestamp.now(tz="UTC")
    up = G[(G.final == 0) & G.wp_home.notna() & G.kickoff.notna() & (G.kickoff > now)]
    path = LOG_DIR / f"{y}.jsonl"
    last = _last(path)
    code = os.environ.get("GITHUB_SHA", "")[:10]
    new = []
    for r in up.itertuples():
        row = {"logged_at": now.isoformat(timespec="seconds"), "gid": int(r.gid), "kickoff": r.kickoff.isoformat(),
               "stype": int(r.stype), "home": int(r.home), "away": int(r.away), "neutral": int(r.neutral),
               **{c: (None if getattr(r, c) is None or getattr(r, c) != getattr(r, c) else round(float(getattr(r, c)), 4)) for c in KEEP},
               "code": code}
        prev = last.get(row["gid"])
        if prev and all(prev.get(c) == row[c] for c in KEEP):
            continue
        new.append(row)
    print(f"prediction log {y}: {len(up)} games ahead, {len(new)} new or changed rows")
    if dry or not new:
        return new
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for row in new:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    return new


def score(season=None):
    """Each logged game's last row before kickoff against what happened: log-loss and Brier score of the published
    chance with absences and at full strength, all games and by kind (regular season, bowls and the playoff)."""
    import numpy as np
    y = C.CURRENT if season is None else season
    path = LOG_DIR / f"{y}.jsonl"
    L = pd.DataFrame([json.loads(x) for x in path.read_text().splitlines() if x.strip()]) if path.exists() else pd.DataFrame()
    if L.empty:
        print("nothing logged yet")
        return L
    L = L[pd.to_datetime(L.logged_at) < pd.to_datetime(L.kickoff)].sort_values("logged_at").groupby("gid").tail(1)
    G = published(y)
    G = G[(G.final == 1) & G.hp.notna() & G.ap.notna() & (G.hp != G.ap)][["gid", "hp", "ap"]]
    X = L.merge(G, on="gid")
    X["y"] = (X.hp > X.ap).astype(float)
    out = []
    for kind, m in (("all", X.index == X.index), ("regular season", X.stype == 2), ("bowls and playoff", X.stype == 3)):
        x = X[m]
        if not len(x):
            continue
        rec = {"games": len(x), "kind": kind}
        for c in ("wp_home", "wp_home_fs"):
            p = x[c].clip(1e-6, 1 - 1e-6)
            rec[f"logloss_{c}"] = float(-(x.y * np.log(p) + (1 - x.y) * np.log(1 - p)).mean())
            rec[f"brier_{c}"] = float(((p - x.y) ** 2).mean())
        out.append(rec)
    T = pd.DataFrame(out)
    print(T.round(4).to_string(index=False))
    return T


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "append"
    if cmd == "append":
        append(dry="--dry" in sys.argv[2:])
    elif cmd == "score":
        score()
