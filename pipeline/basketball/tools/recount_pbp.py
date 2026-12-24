"""recount_pbp.py: the past seasons' play-by-play counters (seed/ext-pbp), counted again after a change to the counting rules,
one game in memory at a time (B402, Dec 2026).

    python3 pipeline/basketball/tools/recount_pbp.py ~/Basketball-Savant/espn-cache <out dir> 2025-26            # one season
    python3 pipeline/basketball/tools/recount_pbp.py ~/Basketball-Savant/espn-cache <out dir> 2025-26 2002-03    # all 24
        [--expect tech,hang,flag,pf,g_5pf,g_q1_2pf] [--games-moved 2019-20] [--into-seed]

The same counts as tools/b43_from_cache.py (espn_history.py's loop, id map and output; the same games of the Mac's ESPN
cache; any network read raises), which holds a whole season of games and the whole archive. This reads each game, counts
it and lets it go. It sets the personal fouls in the plays beside the box score's for each man, writes to <out dir> and
prints, against the seed, which counters moved and for how many men; with --expect, any other counter moving, or a man
appearing or going, is an error, but for the seasons --games-moved names, whose games themselves are other games (B423).
--into-seed copies the files that moved over the seed and records the rules (seed_rules.write): only with every finished
season counted and --expect met.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import resource
import shutil
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import espn_source as S  # noqa: E402
import espn_history as H  # noqa: E402
import espn_tables as T  # noqa: E402
import ext_pbp as P  # noqa: E402
import seed_rules as R  # noqa: E402
from b43_from_cache import _no_network  # noqa: E402

SEED = os.path.join(HERE, "seed", "ext-pbp")


def names_only(o):
    """json object_hook: a player of the archive with just what the id map reads."""
    return {k: v for k, v in o.items() if k != "m"} if "id" in o and "m" in o else o


def game_ids(cache_dir, season):
    """The season's final regular-season games, in b43_from_cache's order (date, then id)."""
    end = min(S.season_dates(season)[1], dt.date.today()).isoformat()
    index = json.load(open(os.path.join(cache_dir, "index.json")))
    return [g for d, g in sorted((v[0], g) for g, v in index.items() if v[0] <= end and v[1] in (2, None))]


def season(name, cache_dir, players):
    """({nba id: counters}, games counted, names not matched, {ESPN id: [fouls in the plays, in the box]}, games
    where a side's box has no fouls)."""
    stubs, fouls, blank = [], defaultdict(lambda: [0, 0]), set()

    def games():
        for gid in game_ids(cache_dir, name):
            with gzip.open(os.path.join(cache_dir, "games", f"{gid}.json.gz"), "rt") as fh:      # missing: an error
                g = json.load(fh)
            if S.counts_in_season(g):
                stubs.append({"players": [{k: p[k] for k in ("eid", "name", "team")} for p in g["players"]]})
                yield H.MN.renamed(g)          # B488, as espn_history.main

    def beside_the_box(g, one):
        """Skips a side whose box score has no fouls at all, as ESPN's has in about 165 games of some seasons (2012-13)."""
        box, side = {p["eid"]: p for p in g["players"]}, Counter()
        for p in box.values():
            side[p["team"]] += p.get("pf") or 0
        for eid, p in box.items():
            if g.get("plays") and side[p["team"]]:
                fouls[eid][0] += one.get(eid, {}).get("pf", 0)
                fouls[eid][1] += p.get("pf") or 0
        blank.update(g["gid"] for t in side if not side[t])

    counts = P.season_counts(games(), T.parse_game, beside_the_box)
    idmap, miss = H.idmap_for(stubs, players)
    out = defaultdict(lambda: defaultdict(float))
    for eid, cnt in counts.items():
        if idmap.get(eid) is not None:
            for k, v in cnt.items():
                out[idmap[eid]][k] += v
    return {str(k): {kk: round(vv, 4) for kk, vv in v.items()} for k, v in out.items()}, len(stubs), miss, fouls, blank


def moved(old, new):
    """(Counter {counter: men it moved for}, men only in one of the two)."""
    c = Counter()
    for pid in set(old) & set(new):
        for k in set(old[pid]) | set(new[pid]):
            if abs(old[pid].get(k, 0) - new[pid].get(k, 0)) > 2e-4:
                c[k] += 1
    return c, set(old) ^ set(new)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cache")
    ap.add_argument("out")
    ap.add_argument("first")
    ap.add_argument("last", nargs="?")
    ap.add_argument("--expect", default="")
    ap.add_argument("--games-moved", default="")
    ap.add_argument("--into-seed", action="store_true")
    a = ap.parse_args(argv)
    S._get = _no_network
    want = {k for k in a.expect.split(",") if k}
    todo = [f"{y}-{str(y + 1)[2:]}" for y in range(int(a.first[:4]), int((a.last or a.first)[:4]) - 1, -1)]
    data = json.load(open(os.path.join(H.PUBLIC, "savant-data.json")), object_hook=names_only)["data"]
    os.makedirs(a.out, exist_ok=True)
    bad, changed = [], []
    for s in todo:
        t0 = time.time()
        new, n, miss, fouls, blank = season(s, os.path.join(os.path.expanduser(a.cache), s), data.get(s, {}).get("players", []))
        json.dump(new, open(os.path.join(a.out, f"{s}.json"), "w"), separators=(",", ":"))
        c, only = moved(json.load(open(os.path.join(SEED, f"{s}.json"))), new)
        print(f"{s}: {n} games, {len(new)} players, {len(miss)} unmapped, {time.time() - t0:.0f}s, "
              f"peak {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1e6 if sys.platform == 'darwin' else 1e3):.0f} MB; "
              f"personal fouls {sum(x for x, _ in fouls.values()):,.0f} in the plays, {sum(y for _, y in fouls.values()):,.0f} in the box, "
              f"the same for {sum(x == y for x, y in fouls.values())} of {len(fouls)} men ({len(blank)} games' box has none); "
              f"men moved: {dict(c.most_common()) or 'none'}" + (f"; only in one: {len(only)}" if only else ""), flush=True)
        if c or only:
            changed.append(s)
        if a.expect and (set(c) - want or only) and s not in a.games_moved.split(","):
            bad.append(s)
    if bad:
        print(f"something else moved in {', '.join(bad)}; the seed is untouched")
        return 1
    if a.into_seed:
        have = sorted(f[:-5] for f in os.listdir(SEED) if f.endswith(".json"))
        if sorted(todo) != have or not want:
            print("--into-seed needs every finished season and --expect; the seed is untouched")
            return 1
        for s in changed:
            shutil.copyfile(os.path.join(a.out, f"{s}.json"), os.path.join(SEED, f"{s}.json"))
        R.write("tools/recount_pbp.py", have, dt.date.today().isoformat())
        print(f"seed/ext-pbp: {len(have)} seasons counted, {len(changed)} written ({', '.join(changed) or 'none moved'}), rules {R.fingerprint()} recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
