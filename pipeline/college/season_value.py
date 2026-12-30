"""
season_value.py: Savant value, worked out from a published season's table (public/cbb/s/<season>.json.gz).

The Python twin of seasonValue in public/savant-cbb.js, for the pipelines that print Savant value: his player rating
without its recruiting part, times his possessions, over 100. Lost games are back in and blowouts count in full
(full_games.py). The page's code is the one readers see; tools/savant-cbb/lists.mjs holds this file to it, every man of
every season.

    python3 season_value.py <season file> ...     -> {"<file>": [value or null, one per player]}
"""
import gzip
import json
import math
import os
import sys


def _round(x):
    """JavaScript's Math.round: a half goes up, below zero too."""
    return math.floor(x + 0.5)


def season_values(doc):
    """[value or None] in the order of doc["players"]; None for the whole season when it has no player ratings."""
    rating = ((doc.get("values") or {}).get("prtg") or {}).get("r")
    if not rating:
        return None
    S = doc["samples"]
    stars = (doc.get("rparts") or {}).get("recruiting") or []
    poss = S.get("poss_g") or S["poss"]
    F = doc.get("full")

    def share(on, off, i):
        on, off = S.get(on), S.get(off)
        return on[i] / (on[i] + off[i]) if on and off and on[i] is not None and off[i] is not None and on[i] > 0 else None

    out = []
    for i in range(len(doc["players"])):
        if rating[i] is None or poss[i] is None:
            out.append(None)
            continue
        live, all_ = share("on_poss", "off_poss", i), share("on_poss_g", "off_poss_g", i)
        full = F["poss"][i] if F else _round(poss[i] if live is None or all_ is None else poss[i] * live / all_)
        better = F["back"].get(str(i), [0, 0, 0])[2] if F else 0
        rate = _round(100 * (rating[i] - ((stars[i] if i < len(stars) else 0) or 0) + better)) / 100
        out.append(_round(rate * full / 10) / 10)
    return out


def by_player(public, season):
    """{(player id, team id): value} for one season on the site; {} for a season that is not on it."""
    path = os.path.join(public, "cbb", "s", f"{season}.json.gz")
    if not os.path.exists(path):
        return {}
    with gzip.open(path) as fh:
        doc = json.load(fh)
    v = season_values(doc) or [None] * len(doc["players"])
    return {(str(p[0]), str(p[2])): v[i] for i, p in enumerate(doc["players"])}


if __name__ == "__main__":
    print(json.dumps({f: season_values(json.load(gzip.open(f))) for f in sys.argv[1:]}))
