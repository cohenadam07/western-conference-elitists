"""
shot_areas.py — the NBA's shot-chart area (SHOT_ZONE_AREA) and range (SHOT_ZONE_RANGE) for a shot whose
only location is x, y: the season in progress, which the cloud builds from ESPN's feed (B51, Dec 2026).

Coordinates are the NBA's: tenths of a foot, the basket at (0, 0), x negative on the shooter's left.

Measured from the NBA's own labels (2024-25 and 2025-26, 438,647 shots), not drawn by hand:
  * range: the zone's three-point flag, then the distance in feet from x, y: under 8, 8-16, 16-24, 24+.
    Every three-point attempt is "24+ ft." whatever its length (a 22-foot corner three too). Agrees with
    the NBA's label on 99.99% of 2025-26 shots (the rest sit on a band's edge).
  * area beyond the arc: corners by side; above the break, Center within 18 degrees of straight on, else
    Left/Right Side Center. 100% of 2025-26 shots.
  * area inside the arc (paint outside the restricted area, and mid-range): the NBA's regions there are not
    a simple shape (the best straight-line rules found agree on 93% of mid-range shots and 97% of paint
    shots), so each one-foot cell takes the label the NBA gave most of the shots in it (seed/shot_areas.json,
    written by `python3 shot_areas.py build <nba shots parquet>...`). A cell with no NBA shots in it takes
    the nearest cell's label within its zone.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GRID = os.path.join(HERE, "seed", "shot_areas.json")
THREES = {"Above the Break 3", "Left Corner 3", "Right Corner 3", "Backcourt"}
INSIDE = ("Mid-Range", "In The Paint (Non-RA)")
C, L, R, LC, RC, BC = "Center(C)", "Left Side(L)", "Right Side(R)", "Left Side Center(LC)", "Right Side Center(RC)", "Back Court(BC)"
_grid = None


def zone_range(zone, x, y):
    if zone == "Backcourt":
        return "Back Court Shot"
    if zone in THREES:
        return "24+ ft."
    if x is None or y is None:
        return None
    d = math.hypot(x, y) / 10.0
    return "Less Than 8 ft." if d < 8 else "8-16 ft." if d < 16 else "16-24 ft." if d < 24 else "24+ ft."


def _cell(x, y):
    return int(round(x / 10.0)), int(round(y / 10.0))


def _load():
    global _grid
    if _grid is None:
        raw = json.load(open(GRID))
        _grid = {z: {tuple(map(int, k.split(","))): v for k, v in cells.items()} for z, cells in raw["cells"].items()}
    return _grid


def area(zone, x, y):
    if zone == "Restricted Area":
        return C
    if zone == "Backcourt":
        return BC
    if zone == "Left Corner 3":
        return L
    if zone == "Right Corner 3":
        return R
    if x is None or y is None:
        return None
    if zone == "Above the Break 3":
        if y > 400:
            return BC
        a = math.degrees(math.atan2(x, y))
        return C if abs(a) <= 18 else (LC if a < 0 else RC)
    if zone in INSIDE:
        cells = _load().get(zone, {})
        k = _cell(x, y)
        if k in cells:
            return cells[k]
        if cells:
            near = min(cells, key=lambda c: (c[0] - k[0]) ** 2 + (c[1] - k[1]) ** 2)
            return cells[near]
    return None


def build(paths):
    """The grid from NBA shot files (Data Room Parquet: zone, area, x, y)."""
    import pandas as pd
    df = pd.concat([pd.read_parquet(p, columns=["zone", "area", "x", "y"]) for p in paths])
    df = df[df.zone.isin(INSIDE) & df.area.notna() & df.x.notna()]
    df["cx"] = (df.x / 10.0).round().astype(int)
    df["cy"] = (df.y / 10.0).round().astype(int)
    top = df.groupby(["zone", "cx", "cy"]).area.agg(lambda s: s.value_counts().index[0]).reset_index()
    cells = {z: {f"{r.cx},{r.cy}": r.area for r in top[top.zone == z].itertuples()} for z in INSIDE}
    out = {"note": "NBA shot-chart area by one-foot cell inside the arc: the label the NBA gave most shots in the cell. "
                   "Built by pipeline/basketball/shot_areas.py from " + ", ".join(os.path.basename(p) for p in paths),
           "shots": int(len(df)), "cells": cells}
    with open(GRID, "w") as f:
        json.dump(out, f, separators=(",", ":"), sort_keys=True)
    print(f"{GRID}: {sum(len(v) for v in cells.values())} cells from {len(df):,} shots")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "build":
        build(sys.argv[2:])
    else:
        print(__doc__)
