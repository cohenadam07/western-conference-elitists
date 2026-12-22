"""board.py — the front page's file, bcs/board.json, made from the coach pages the build has just written.

    python3 pipeline/basketball/coaching/board.py            # rebuild public/bcs/board.json from the pages on disk

Two things the page needs without opening every coach:

  coaches  every coach of the season in progress: his team and record in it, and each stat's value and percentile for his
           career and for this season, copied from his page. A trailing 1 marks an early read (modules.early_reads).
  travels  does a stat belong to the coach or to his roster? The correlation of its season percentile
             stay  from one season to the next, same coach and same team
             move  from his last ranked season with one team to his first with the next
           and a level from the smaller of the two: 3 at .30 and up, 2 at .15 and up, 1 below. Only ranked, finished
           seasons count, a team-season two coaches shared is left out of `stay`, and a stat with under MIN_PAIRS pairs on
           either side gets no level.

Nothing here is a new measurement of a coach; test_board.py and tools/savant-bcoaching/check.mjs hold it to the pages.
"""
import json
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(HERE, "..", "..", "..", "public")
MIN_PAIRS = 25
LEVELS = ((3, .30), (2, .15))


def next_season(s):
    y = int(s[:4]) + 1
    return f"{y}-{str(y + 1)[2:]}"


def pairs(rows, key):
    """(stay, move) pairs of one stat's season percentiles. rows: (season, team, coach, {stat: percentile})."""
    seats, careers = {}, {}
    for r in rows:
        seats.setdefault((r[0], r[1]), []).append(r)
        careers.setdefault(r[2], []).append(r)
    stay, move = [], []
    for (season, team), here in seats.items():
        after = seats.get((next_season(season), team), [])
        if len(here) == len(after) == 1 and here[0][2] == after[0][2] and key in here[0][3] and key in after[0][3]:
            stay.append((here[0][3][key], after[0][3][key]))
    for seasons in careers.values():
        seasons = sorted(seasons, key=lambda r: r[0])
        for a, b in zip(seasons, seasons[1:]):
            if a[1] != b[1] and key in a[3] and key in b[3]:
                move.append((a[3][key], b[3][key]))
    return stay, move


def correlation(ps):
    if len(ps) < MIN_PAIRS:
        return None
    x, y = zip(*ps)
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return round(statistics.correlation(x, y), 2)


def travels(rows, keys):
    out = {}
    for key in keys:
        stay, move = pairs(rows, key)
        rs, rm = correlation(stay), correlation(move)
        level = None if rs is None or rm is None else next((n for n, line in LEVELS if min(rs, rm) >= line), 1)
        out[key] = dict(stay=rs, stay_n=len(stay), move=rm, move_n=len(move), level=level)
    return out


def ranked_rows(pages, current):
    return [(s["season"], s["team"], p["id"], s["pct"]) for p in pages for s in p["seasons"]
            if s.get("ranked") and s.get("pct") and s["season"] != current]


def cell(value, pct, early):
    if pct is not None:
        return [value, pct]
    return [value, early, 1] if early is not None else [value, None]


def coach_entry(page, current):
    seasons = [s for s in page["seasons"] if s["season"] == current]
    if not seasons:
        return None
    s = seasons[-1]
    ranked = (s.get("pct") if s.get("ranked") else s.get("live_pct")) or {}
    early = s.get("early") or {}
    at = page["career"]["all_time"]
    return dict(name=page["name"], team=s["team"], w=s["w"], l=s["l"], seasons=at["seasons"],
                career={k: cell(v["v"], v.get("pct"), v.get("early")) for k, v in page["career"]["stats"].items() if v.get("v") is not None},
                now={k: cell(v[0], ranked.get(k), early.get(k)) for k, v in (s.get("values") or {}).items() if v and v[0] is not None})


def make(index, pages):
    current = index["meta"]["current"]
    coaches = {p["id"]: coach_entry(p, current) for p in pages}
    return dict(season=current, through=index["meta"]["through"], min_pairs=MIN_PAIRS,
                travels=travels(ranked_rows(pages, current), [s["key"] for s in index["stats"]]),
                coaches={k: v for k, v in sorted(coaches.items()) if v})


def write(public=PUBLIC):
    root = os.path.join(public, "bcs")
    with open(os.path.join(root, "index.json")) as fh:
        index = json.load(fh)
    pages = []
    for c in index["coaches"]:
        with open(os.path.join(root, "c", f"{c['id']}.json")) as fh:
            pages.append(json.load(fh))
    board = make(index, pages)
    with open(os.path.join(root, "board.json"), "w") as fh:
        json.dump(board, fh, separators=(",", ":"), allow_nan=False)
    return board


if __name__ == "__main__":
    b = write()
    print("wrote public/bcs/board.json:", len(b["coaches"]), "coaches of", b["season"], "·", sum(1 for t in b["travels"].values() if t["level"]), "stats with a level")
