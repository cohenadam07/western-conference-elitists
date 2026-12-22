"""
rebuild_selfcr.py: Self-creation for finished seasons, from the closest-defender tables the rest of the card uses (B403).

The NBA re-published its 2024-25 and 2025-26 closest-defender tables after the archive was built in July 2026. The shot
splits and the defender-distance threes were built from the new tables in October; Self-creation kept the old ones
(Durant 2025-26: 817 shots with a defender within 4 feet, where the shot split beside it has 974). This remakes the one
stat with the engine's own selfcr_values, for every window whose four bands are in the cache, and then runs the check the
nightly refresh runs (defender_check.py) against the published shot splits.

    python3 pipeline/basketball/rebuild_selfcr.py --cache ~/Basketball-Savant/cache --check 2024-25 2025-26   # writes nothing
    python3 pipeline/basketball/rebuild_selfcr.py --cache ~/Basketball-Savant/cache 2024-25 2025-26

No network: a season window that is not in the cache stops the run. A shorter window that is not (2024-25's last 75
games) is removed, so no window is left on the old tables. Exit 1 when the check still finds a disagreement.
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import savant_config as C  # noqa: E402
import savant_engine as E  # noqa: E402
import defender_check as D  # noqa: E402

BANDS = ("range_very_tight", "range_tight", "range_open", "range_wide")


def cached(season, ln):
    p = dict(season=season, season_type_all_star=C.SEASON_TYPE)
    if ln:
        p["last_n_games_nullable"] = ln
    f = C.FIELD_MAP["ptshot"]
    return all(os.path.exists(os.path.join(C.CACHE_DIR, E._key("LeagueDashPlayerPtShot", dict(p, close_def_dist_range_nullable=f[b]), 0) + ".json"))
               for b in BANDS)


def values(season, ln):
    """{player id: {"v", "n"}} from the four cached bands, or None when they are not all there."""
    if not cached(season, ln):
        return None
    vt, tt, op, wd = (E.load_ptshot(ln, b, season) for b in BANDS)
    return {int(pid): {"v": v, "n": n} for pid, v, n in E.selfcr_values(vt, tt, [op, wd], C.FIELD_MAP["ptshot"])}


def rebuild(players, by_window):
    """Every player's Self-creation from {window: values}, in place. -> [(name, old season cell, new one)]."""
    moved = []
    for p in players:
        old = p["m"].get("selfcr") or {}
        new = {w: by_window[w][p["id"]] for w in C.WINDOWS if by_window.get(w) and p["id"] in by_window[w]}
        if (old.get("season") or {}) != (new.get("season") or {}):
            moved.append((p.get("name"), old.get("season"), new.get("season")))
        if new:
            p["m"]["selfcr"] = new
        else:
            p["m"].pop("selfcr", None)
    return moved


def _light(o):
    """A player with only what the check needs, so --check runs in about 200 MB (the real run holds the archive, 1 GB)."""
    return {"id": o["id"], "name": o.get("name"), "m": {k: v for k, v in o["m"].items() if k == "selfcr"}} if "id" in o and "m" in o else o


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("seasons", nargs="+")
    ap.add_argument("--public", default=os.path.join(HERE, "..", "..", "public"))
    ap.add_argument("--cache", required=True, help="the Mac's NBA cache (read only)")
    ap.add_argument("--check", action="store_true", help="say what would change, write nothing")
    a = ap.parse_args(argv)
    C.CACHE_DIR = os.path.expanduser(a.cache)
    path = os.path.join(a.public, "savant-data.json")
    archive = json.load(open(path), object_hook=_light if a.check else None)
    bad = 0
    for s in a.seasons:
        by_window = {w: values(s, ln) for w, ln in C.WINDOWS.items()}
        if by_window["season"] is None:
            sys.exit(f"{s}: the four closest-defender tables are not in {C.CACHE_DIR}; nothing written, nothing fetched")
        panels = json.load(open(os.path.join(a.public, "savant-ext", "panels", f"{s}.json")))
        moved = rebuild(archive["data"][s]["players"], by_window)
        diffs = [abs(o["v"] - n["v"]) for _, o, n in moved if o and n and o.get("v") is not None]
        print(f"{s}: {len(moved)} players change; change in the share, median {statistics.median(diffs) if diffs else 0:.1f}, "
              f"largest {max(diffs, default=0):.1f}; windows remade: {', '.join(w for w in C.WINDOWS if by_window[w])}")
        for line in D.check(archive, panels, s):
            bad += 1
            print("  still wrong: " + line)
    if a.check or bad:
        print("nothing written")
    else:
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            f.write(json.dumps(archive, separators=(",", ":")))
        os.replace(tmp, path)
        print("wrote", path)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
