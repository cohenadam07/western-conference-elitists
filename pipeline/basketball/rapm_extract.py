"""
rapm_extract.py — the repaired RAPM stints for finished seasons, from the Mac's ESPN archive.

    python3 rapm_extract.py 2002-03 2025-26     # -> $RAPM_OUT/stints/<season>.json.gz

The same rapm_stints.rows() that coaching/gamefile.py calls, over the same cached games, with
ESPN athlete ids mapped to NBA ids by the coaching build's own map (out/bcs/games/<season>,
"idmap"), so a player here is the player on his card. Regular season only (ESPN type 2).
The season in progress comes from the coaching pass instead (process.py -> games[*]["rapm"]).

A season file: {"season", "games": [{"gid", "date", "home", "away", "neutral", "rows", "check"}]}
"""
import concurrent.futures as cf
import gzip
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))
import espn_games as G  # noqa: E402
import espn_tables as T  # noqa: E402
import rapm_stints as RS  # noqa: E402

BCS_OUT = os.environ.get("BCS_OUT") or os.path.expanduser("~/Basketball-Savant/out/bcs")
OUT = os.environ.get("RAPM_OUT") or os.path.expanduser("~/Basketball-Savant/out/rapm")


def _work(args):
    season, gid = args
    with gzip.open(os.path.join(G.CACHE_ROOT, season, "games", f"{gid}.json.gz"), "rt") as fh:
        g = json.load(fh)
    try:
        pa = RS.attempted(g)                 # before parse_game rewrites it
        r = RS.rows(g, T.parse_game(g), pa)
    except Exception as e:  # noqa
        return gid, None, repr(e)[:200]
    ext = g.get("extra") or {}
    return gid, {"gid": str(gid), "date": g["date"], "home": g["home"], "away": g["away"], "neutral": bool(ext.get("neutral")), **r}, None


def remap(game, idmap):
    m = lambda e: idmap.get(str(e), f"e{e}")  # noqa: E731
    for s in game["rows"]:
        s[3] = [m(e) for e in s[3]]
        s[4] = [m(e) for e in s[4]]
        for sh in s[10] + s[11]:
            sh[0] = m(sh[0])
    return game


def extract(season, workers=6, log=print):
    t0 = time.time()
    idx = G.index_of(season)
    gids = sorted((g for g, v in idx.items() if v[1] == 2), key=lambda g: (idx[g][0], g))
    with gzip.open(os.path.join(BCS_OUT, "games", f"{season}.json.gz"), "rt") as fh:
        idmap = json.load(fh)["idmap"]
    games, errors = [], []
    with cf.ProcessPoolExecutor(workers) as ex:
        for gid, x, err in ex.map(_work, [(season, g) for g in gids], chunksize=20):
            if err:
                errors.append((gid, err))
            else:
                games.append(remap(x, idmap))
    os.makedirs(os.path.join(OUT, "stints"), exist_ok=True)
    dst = os.path.join(OUT, "stints", f"{season}.json.gz")
    with gzip.open(dst + ".tmp", "wt") as fh:
        json.dump({"season": season, "games": games, "errors": errors}, fh, separators=(",", ":"))
    os.replace(dst + ".tmp", dst)
    log(f"{season}: {len(games)} games, {sum(len(g['rows']) for g in games)} stints, {len(errors)} errors ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    a = sys.argv[1:]
    y0, y1 = int(a[0][:4]), int((a[1] if len(a) > 1 else a[0])[:4])
    for y in range(y0, y1 + 1):
        extract(f"{y}-{str(y + 1)[2:]}")
