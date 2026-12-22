"""
inject_rapm.py — put RAPM (both numbers, their ranges and the breakdown panel) into the finished seasons'
savant-ext files without rebuilding the other stats in them, as inject_mhunt.py does for isolation targeting.

    python3 pipeline/basketball/inject_rapm.py [--public public] [--seasons 2024-25,2025-26]

Reads seed/ext-rapm/<season>.json (rapm.py seed) and runs the pass a full history build runs
(ext_engine.rapm_pass), so build_ext.py gives the same cells. Every finished season file is laid out on the
current key list, the RAPM cells are cleared and refilled, and the player files, the same-age pools and
withheld.json are rebuilt. The season in progress is left alone: the cloud refresh writes it after every slate.
No network.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ext_config as XC  # noqa: E402
import ext_engine as XE  # noqa: E402
import ext_files as XFL  # noqa: E402
from inject_mtchc import relayout  # noqa: E402

KEYS = [m["key"] for m in XC.EXT_METRICS if m["fam"] == "rapm"]


def inject(season, doc, pdoc, players, seed):
    """RAPM into one season's two documents, in place. -> players filled (0 where the season has no seed)."""
    at = [doc["keys"].index(k) for k in KEYS]
    for w in doc["players"].values():              # clear, so a rerun never keeps a stale cell
        for row in w.values():
            for i in at:
                row[i] = None
    for pan in pdoc["players"].values():
        pan.pop("rp", None)
    work = [{"id": p["id"], "m": {}} for p in players if isinstance(p.get("id"), int)]
    n = XE.rapm_pass(season, work, seed)
    vals, panels = XFL.split(work)
    for pid, by_key in vals.items():
        row = doc["players"].setdefault(str(pid), {}).setdefault("season", [None] * len(XFL.KEYS))
        for k, i in zip(KEYS, at):
            c = (by_key.get(k) or {}).get("season")
            if c:
                row[i] = [c["v"], c["n"]]
    for pid, pan in panels.items():
        pdoc["players"].setdefault(str(pid), {})["rp"] = pan["rp"]
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", default=os.path.join(HERE, "..", "..", "public"))
    ap.add_argument("--seasons", default="all")
    a = ap.parse_args()
    public = os.path.abspath(a.public)
    archive = json.load(open(os.path.join(public, "savant-data.json")))["data"]
    live = (json.load(open(os.path.join(public, "savant-current.json"))).get("seasons") or [None])[0]
    only = None if a.seasons == "all" else set(a.seasons.split(","))
    for fn in sorted(os.listdir(os.path.join(public, "savant-ext", "s"))):
        season = fn[:-5]
        if not fn.endswith(".json") or season == live:
            continue
        doc = relayout(json.load(open(XFL.season_path(public, season))))
        players = (archive.get(season) or {}).get("players") or []
        sp = os.path.join(HERE, "seed", "ext-rapm", f"{season}.json")
        seed = json.load(open(sp)) if os.path.exists(sp) and (only is None or season in only) else None
        if seed and players:
            pp = XFL.panels_path(public, season)
            pdoc = json.load(open(pp))
            n = inject(season, doc, pdoc, players, seed)
            XFL.write(pp, pdoc)
            have = sum(1 for p in players if p.get("qualified") and (((doc["players"].get(str(p["id"])) or {}).get("season") or [None] * len(XFL.KEYS))[XFL.KEYS.index("rapm1")]))
            print(f"  {season}: RAPM on {n} players; {have} of {sum(1 for p in players if p.get('qualified'))} qualified")
        XFL.write(XFL.season_path(public, season), doc)
    print(f"  withheld.json: {XFL.write_withheld(public, live)} seasons")
    import build_ext
    print(f"  player files: {build_ext.build_players(public, archive, live)}")
    index = json.load(open(XFL.index_path(public)))
    index["keys"] = len(XFL.KEYS)
    XFL.write(XFL.index_path(public), index)
    import age_pools
    age_pools.build(public)


if __name__ == "__main__":
    main()
