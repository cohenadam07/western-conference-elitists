"""
rapm_extract.py — the RAPM stints (rapm_stints.rows) for finished seasons, from the Mac's ESPN archive.

    python3 rapm_extract.py 2003-04 2025-26     # -> $RAPM_OUT/stints/<season>.json.gz

ESPN athlete ids become NBA ids by NBA Savant's own history map (espn_history.idmap_for), so a player here
is the player on his card. Regular season only (ESPN type 2, the games the NBA counts). The season in
progress doesn't come from here: cloud_refresh.py hands rapm_live.py the games it has just parsed.

A season file: {"season", "games": [{"gid", "date", "home", "away", "neutral", "rows", "check"}], "errors"}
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
import espn_history as EH  # noqa: E402
import espn_tables as T  # noqa: E402
import rapm_stints as RS  # noqa: E402
from espn_source import without_repeats  # noqa: E402

OUT = os.environ.get("RAPM_OUT") or os.path.expanduser("~/Basketball-Savant/out/rapm")


def neutral(g):
    """No home court: ESPN's own flag, and every game of the 2020 bubble (July 30 to August 14, all of them at
    Disney World), which ESPN files with an ordinary home team."""
    return bool((g.get("extra") or {}).get("neutral")) or "2020-07-01" <= g["date"] <= "2020-10-31"


def game(g):
    """One normalized ESPN game -> its RAPM record, players still under ESPN ids."""
    g = without_repeats(g)
    return {"gid": str(g["gid"]), "date": g["date"], "home": g["home"], "away": g["away"],
            "neutral": neutral(g), **RS.rows(g, T.parse_game(g))}


def _work(args):
    season, gid = args
    try:
        with gzip.open(os.path.join(G.CACHE_ROOT, season, "games", f"{gid}.json.gz"), "rt") as fh:
            g = json.load(fh)
        if not G.counts(g):                  # the NBA Cup final: in an index written before B157, in no standings
            return gid, None, None, None
        who = {"date": g["date"], "players": [{k: p.get(k) for k in ("eid", "name", "team")} for p in g["players"]]}
        return gid, game(g), who, None
    except Exception as e:  # noqa
        return gid, None, None, repr(e)[:200]


def remap(x, idmap):
    """ESPN ids -> NBA ids, in place; a man with no NBA id keeps "e<ESPN id>"."""
    m = lambda e: idmap.get(str(e), f"e{e}")  # noqa: E731
    for r in x["rows"]:
        r[3], r[4] = [m(e) for e in r[3]], [m(e) for e in r[4]]
        for sh in r[10] + r[11]:
            sh[0] = m(sh[0])
    return x


def extract(season, archive, workers=4, log=print):
    t0 = time.time()
    idx = G.index_of(season)
    gids = sorted((g for g, v in idx.items() if v[1] == 2), key=lambda g: (idx[g][0], g))
    games, people, errors = [], [], []
    with cf.ProcessPoolExecutor(workers) as ex:
        for gid, x, who, err in ex.map(_work, [(season, g) for g in gids], chunksize=20):
            if err:
                errors.append((gid, err))
            elif x:
                games.append(x)
                people.append(who)
    idmap, miss = EH.idmap_for(people, EH.archive_players(season, archive))
    idmap = {str(k): v for k, v in idmap.items()}
    games = [remap(x, idmap) for x in games]
    os.makedirs(os.path.join(OUT, "stints"), exist_ok=True)
    dst = os.path.join(OUT, "stints", f"{season}.json.gz")
    with gzip.open(dst + ".tmp", "wt") as fh:
        json.dump({"season": season, "games": games, "errors": errors}, fh, separators=(",", ":"))
    os.replace(dst + ".tmp", dst)
    log(f"{season}: {len(games)} games, {sum(len(g['rows']) for g in games)} stints, {len(miss)} players without an NBA id, "
        f"{len(errors)} errors ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    a = sys.argv[1:]
    y0, y1 = int(a[0][:4]), int((a[1] if len(a) > 1 else a[0])[:4])
    data = json.load(open(os.path.join(EH.PUBLIC, "savant-data.json")))
    for y in range(y0, y1 + 1):
        extract(f"{y}-{str(y + 1)[2:]}", data)
