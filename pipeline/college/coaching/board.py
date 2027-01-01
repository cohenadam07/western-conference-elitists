"""board.py — CBB Coaching Savant's front page file, cbcs/board.json.gz, made from the coach pages the build has just written.

    python3 pipeline/college/coaching/board.py            # rebuild public/cbcs/board.json.gz from the pages on disk

NBA Coaching Savant's board (pipeline/basketball/coaching/board.py: read its docstring), for some 370 coaches in place of
30. The pairs, the correlations and the dots are its functions, used as they are. Two things differ:

  layout   a column per stat instead of a cell per coach, about a third of the bytes: `coaches` is a list, and
           stats[key].career and .now are {v: values, p: percentiles, e: early reads}, each list in the coaches' order
  teams    each coach carries his conference and his team's rank on CBB Savant (cbb/teams/<season>.json.gz), for the
           conference filter and the line under his name

Percentiles are copied from the pages, so each belongs to its page's pool: pools[key] is the career pool, live_pools[key]
this season's.
"""
import gzip
import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(HERE, "..", "..", "..", "public")
_spec = importlib.util.spec_from_file_location("nba_board", os.path.join(HERE, "..", "..", "basketball", "coaching", "board.py"))
NB = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(NB)

# as CBB Savant names them (CONF in public/college-basketball-savant.html); check.mjs compares the two
CONF = {1: "America East", 2: "ACC", 3: "A-10", 4: "Big East", 5: "Big Sky", 6: "Big South", 7: "Big Ten", 8: "Big 12", 9: "Big West", 10: "CAA",
        11: "CUSA", 12: "Ivy", 13: "MAAC", 14: "MAC", 16: "MEAC", 18: "MVC", 19: "NEC", 20: "OVC", 21: "Pac-12", 22: "Patriot", 23: "SEC", 24: "SoCon",
        25: "Southland", 26: "SWAC", 27: "Sun Belt", 29: "WCC", 30: "WAC", 44: "Mountain West", 45: "Horizon", 46: "ASUN", 49: "Summit", 57: "Great West", 62: "American"}


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def column(cells):
    """[value, percentile, early] cells, one per coach (None where he has no value) -> {v, p, e}."""
    def of(i):
        return [c[i] if c else None for c in cells]
    out = dict(v=of(0), p=of(1))
    if any(c and len(c) > 2 for c in cells):
        out["p"] = [None if c and len(c) > 2 else c[1] if c else None for c in cells]
        out["e"] = [c[1] if c and len(c) > 2 else None for c in cells]
    return out


def pools_of(pages, current):
    career, now = {}, {}
    for p in pages:
        for k, v in p["career"]["stats"].items():
            if v.get("pool"):
                career[k] = v["pool"]
        for s in p["seasons"]:
            if s["season"] == current:
                now.update({k: n for k, n in (s.get("live_pools") or {}).items() if n})
    return career, now


def ranked_rows(pages, current):
    """Every ranked season, also one with no percentile of its own. Western Kentucky 2011-12 is why: Ken McDonald's 16
    games there carry none, and leaving him out made the bench look like Ray Harper's alone, a man who "stayed"."""
    return [(s["season"], s["team"], p["id"], s.get("pct") or {}) for p in pages for s in p["seasons"]
            if s.get("ranked") and s["season"] != current]


def make(index, pages, teams):
    current, keys = index["meta"]["current"], [s["key"] for s in index["stats"]]
    entries = sorted((p["id"], NB.coach_entry(p, current)) for p in pages)
    entries = [(cid, e) for cid, e in entries if e]
    career, now = pools_of(pages, current)
    by_team = {str(t["id"]): t for t in teams}
    stats = {}
    for k in keys:
        cols = {span: column([e[span].get(k) for _, e in entries]) for span in ("career", "now") if any(k in e[span] for _, e in entries)}
        if cols:
            stats[k] = cols
    rows = []
    for cid, e in entries:
        t = by_team.get(e["team"], {})
        rows.append(dict(id=cid, name=e["name"], team=e["team"], w=e["w"], l=e["l"], seasons=e["seasons"],
                         conf=CONF.get(int(t["conf"])) if t.get("conf") else None, rank=t.get("rank")))
    return dict(season=current, through=index["meta"]["through"], min_pairs=NB.MIN_PAIRS, travels=NB.travels(ranked_rows(pages, current), keys),
                pools=career, live_pools=now, coaches=rows, stats=stats)


def write(public=PUBLIC):
    root = os.path.join(public, "cbcs")
    index = read(os.path.join(root, "index.json.gz"))
    pages = [read(os.path.join(root, "c", f"{c['id']}.json.gz")) for c in index["coaches"]]
    # the season's teams come from the site's own folder: a build into another folder writes cbcs/ only
    season = f"{index['meta']['current']}.json.gz"
    teams = next(p for p in (os.path.join(r, "cbb", "teams", season) for r in (public, PUBLIC)) if os.path.exists(p))
    board = make(index, pages, read(teams)["teams"])
    with open(os.path.join(root, "board.json.gz"), "wb") as fh:
        fh.write(gzip.compress(json.dumps(board, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(), 6, mtime=0))
    return board


if __name__ == "__main__":
    b = write()
    print("wrote public/cbcs/board.json.gz:", len(b["coaches"]), "coaches of", b["season"], "·", sum(1 for t in b["travels"].values() if t["level"]), "stats with a level")
