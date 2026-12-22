"""movers.py — every player with seasons in two or more of: EuroLeague, EuroCup, Next Gen, NBA, D1. §5.

The translation layer's training set (the next build). For each person: the seasons on each side and
the per-possession rates on each side, from each product's own published numbers:
  international  this build (public/intl/<league>/<season>/players.json, raw values, garbage time out)
  NBA            NBA Savant, public/savant-data.json, `m.<stat>.season.v` (per 75 -> per possession)
  D1             CBB Savant, public/cbb/s/<season>.json, `values.<stat>.r` (stored per possession)
Links come from links.py (identity.load_links); an unlinked player has only his international side.
Counts by pair are reported both ways round (unordered) and by direction (where he played first).

Writes public/intl/movers.json and OUT/identity/movers-report.json.
"""
import gzip
import json
import os
import sys
from collections import Counter, defaultdict
from itertools import combinations

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import build as B  # noqa: E402
from intl import identity as ID  # noqa: E402
from intl import leagues as L  # noqa: E402

SITE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "public"))
INTL_KEYS = ["pts", "ast", "reb", "ts", "usg", "fg3", "ft", "tov_pct", "ast_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct", "tpar", "ftr"]
# NBA Savant metric -> (our key, divisor to per possession or None for a rate already comparable)
NBA = {"pts": ("pts", 75), "ast75": ("ast", 75), "reb75": ("reb", 75), "ts": ("ts", 0.01), "usg": ("usg", None),
       "tp3": ("fg3", None), "ft": ("ft", None), "stlpct": ("stl_pct", None), "blkpct": ("blk_pct", None),
       "tp3r": ("tpar", None), "ftr": ("ftr", None)}
CBB = ["pts", "ast", "reb", "ts", "usg", "fg3", "ft", "tov_pct", "ast_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct", "tpar", "ftr"]


def _r(x, d=4):
    return None if x is None else round(float(x), d)


def nba_side(ids):
    p = os.path.join(SITE, "savant-data.json")
    if not os.path.exists(p) or not ids:
        return {}
    d = json.load(open(p))
    out = defaultdict(list)
    for s in d["seasons"]:
        for pl in (d["data"].get(s) or {}).get("players") or []:
            if str(pl.get("id")) not in ids:
                continue
            m = pl.get("m") or {}
            row = {"season": s, "team": pl.get("team"), "mpg": ((m.get("mpg") or {}).get("season") or {}).get("v"),
                   "n": ((m.get("pts") or {}).get("season") or {}).get("n")}
            for k, (ours, div) in NBA.items():
                v = ((m.get(k) or {}).get("season") or {}).get("v")
                if v is not None:
                    row[ours] = _r(v / div if div and div != 0.01 else (v * 100 if div == 0.01 else v))
            out[str(pl["id"])].append(row)
    return out


def cbb_side(ids):
    d_ = os.path.join(SITE, "cbb", "s")
    out = defaultdict(list)
    if not os.path.isdir(d_) or not ids:
        return out
    for f in sorted(os.listdir(d_)):
        d = json.load(gzip.open(os.path.join(d_, f)))
        cols = d["cols"]
        ix = {c: i for i, c in enumerate(cols)}
        for i, pl in enumerate(d["players"]):
            pid = str(pl[ix["id"]])
            if pid not in ids:
                continue
            row = {"season": d["season"], "team": pl[ix["team"]], "gp": pl[ix["gp"]], "min": pl[ix["min"]]}
            for k in CBB:
                v = (d["values"].get(k) or {}).get("r")
                if v is not None and i < len(v) and v[i] is not None:
                    row[k] = _r(v[i])
            out[pid].append(row)
    return out


def build(all_out=None, log=print):
    links = ID.load_links()
    intl = defaultdict(lambda: defaultdict(list))
    names = {}
    if all_out is None:
        all_out = {}
        for l in L.published():
            for lbl in L.season_labels(l["key"]):
                p = os.path.join(B.PUBLIC, l["key"], lbl, "players.json.gz")
                if os.path.exists(p):
                    all_out[(l["key"], lbl)] = json.load(gzip.open(p))
    for (lg, lbl), out in all_out.items():
        keys = out["keys"] if "keys" in out else out["stats"]
        ix = {k: i for i, k in enumerate(keys)}
        for p in out["players"]:
            names[p["id"]] = p["name"]
            intl[p["id"]][lg].append({"season": lbl, "team": p["team"], "gp": p["gp"], "min": p["min_all"] if p.get("min_all") is not None else p["min"], "poss": p["poss"],
                                     **{k: p["raw"][ix[k]] for k in INTL_KEYS if k in ix}})
    nba = nba_side({str(v["nba"]) for v in links.values() if v.get("nba")})
    cbb = cbb_side({str(v["cbb"]) for v in links.values() if v.get("cbb")})
    rows, pair_u, pair_d = [], Counter(), Counter()
    for pid, sides in intl.items():
        lk = links.get(pid) or {}
        dom = {k: v for k, v in sides.items()}
        if lk.get("nba") and nba.get(str(lk["nba"])):
            dom["nba"] = nba[str(lk["nba"])]
        if lk.get("cbb") and cbb.get(str(lk["cbb"])):
            dom["d1"] = cbb[str(lk["cbb"])]
        if len(dom) < 2:
            continue
        first = {k: min(s["season"] for s in v) for k, v in dom.items()}
        for a, b in combinations(sorted(dom), 2):
            pair_u[f"{a} <-> {b}"] += 1
            x, y = sorted((a, b), key=lambda k: first[k])
            pair_d[f"{x} -> {y}"] += 1
        rows.append({"id": pid, "name": names.get(pid), "domains": sorted(dom, key=lambda k: first[k]),
                     "links": lk, "sides": dom})
    rows.sort(key=lambda r: r["name"] or "")
    rep = {"players": len(rows), "pairs": dict(pair_u.most_common()), "directions": dict(pair_d.most_common())}
    B.write("movers", {"note": "Per-possession rates on each side (percentages as percentages). Training set for the translation layer.",
                       "domains": [l["key"] for l in L.published()] + ["nba", "d1"], "report": rep, "players": rows})
    with open(os.path.join(ID.ID_OUT, "movers-report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    log(f"movers {rep['players']}; pairs {rep['pairs']}")
    return rep


if __name__ == "__main__":
    build()
