"""zones.py — shot coordinates to WCE zones on FIBA geometry, and the fit that proves the units.

The shot file's COORD_X / COORD_Y are centimetres from the centre of the basket, x across the court,
y toward half court (fitted Dec 2 2026 on 12,974 shots of 2026-27: threes sit at 6.71 m and beyond
at the 0.5th percentile, corner threes at |x| >= 6.58 m at the 1st; 3% of shots have y < 0, behind
the rim's centre). The same fit runs on every season (fit()) and a season whose threes do not land
beyond its line drops its shot maps.

FIBA geometry by era (leagues.three_line):
  2010-11 on   arc 6.75 m; straight corner lines 6.60 m from the basket's centre line, which meet
               the arc at y = sqrt(6.75^2 - 6.60^2) = 1.42 m
  before       arc 6.25 m; straight to the baseline from y = 0
Zones follow NBA Savant's basic zones, adapted:
  rim    restricted area, within 1.25 m (FIBA's no-charge semicircle)
  smid   twos from 1.25 m to 4.2 m (the free-throw line's distance from the basket)
  lmid   twos from 4.2 m to the line
  c3     threes on the straight corner part
  ab3    threes above the break
Two versus three always comes from the action type, never from geometry.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import leagues as L  # noqa: E402

RIM_M = 1.25
SMID_M = 4.2
TOL_M = 0.10
TRANSITION_S = 6.0    # a shot within 6 s of the ball changing hands. Measured on 2026-27 made shots
                      # against the shot file's fast-break flag: agreement peaks at 92.2% at 5-6 s and
                      # 6 s matches the flag's rate (14.1% vs 13.3%)


def tags(s):
    """(transition, second chance, off a turnover) for one rebuilt shot, from our possession log.
    The shot file's own flags exist only on made shots, so they can't describe misses."""
    sc = s.get("since_change")
    return (sc is not None and sc <= TRANSITION_S, bool(s.get("after_oreb")),
            s.get("poss_start") in ("steal", "dead_tov"))          # the line's own width and scorer placement: 10 cm either side
ZONES = ("rim", "smid", "lmid", "c3", "ab3")
LABELS = {"rim": "Restricted area", "smid": "Short mid-range", "lmid": "Long two", "c3": "Corner 3",
          "ab3": "Above the break 3"}


def geometry(lbl):
    arc, corner = L.three_line(lbl)
    if arc >= 6.75:
        break_y = math.sqrt(arc * arc - corner * corner)
    else:
        break_y = 0.0
    return arc, corner, break_y


def metres(x, y):
    return math.hypot(x, y) / 100.0


def zone(x, y, three, lbl):
    """(zone, distance in metres) or (None, None) without coordinates."""
    if x is None or y is None:
        return None, None
    d = metres(x, y)
    if three:
        _, corner, break_y = geometry(lbl)
        return ("c3" if y / 100.0 <= break_y and abs(x) / 100.0 >= corner - 0.5 else "ab3"), d
    if d <= RIM_M:
        return "rim", d
    if d <= SMID_M:
        return "smid", d
    return "lmid", d


def beyond(x, y, lbl):
    """Is (x, y) beyond the season's three-point line, within tolerance?"""
    arc, corner, break_y = geometry(lbl)
    ax, yy = abs(x) / 100.0, y / 100.0
    if yy <= break_y:
        return ax >= corner - TOL_M
    return math.hypot(ax, yy) >= arc - TOL_M


def fit(shots, lbl):
    """The coordinate check for one season: share of threes beyond the line, share of twos inside it,
    and the observed corner and arc distances (1st percentiles). Spec gate: threes beyond >= 99%."""
    th = [s for s in shots if s.get("three") and s.get("x") is not None]
    tw = [s for s in shots if not s.get("three") and s.get("x") is not None]
    out = {"located": len(th) + len(tw), "of": len(shots)}
    if not th:
        out.update({"threes_beyond": None, "pass": False})
        return out
    b = sum(1 for s in th if beyond(s["x"], s["y"], lbl))
    inside = sum(1 for s in tw if not beyond(s["x"], s["y"], lbl))
    arc_d = sorted(metres(s["x"], s["y"]) for s in th if s["y"] / 100.0 > geometry(lbl)[2] + 0.5)
    cor = sorted(abs(s["x"]) / 100.0 for s in th if s["y"] / 100.0 <= geometry(lbl)[2])
    pct = lambda a, q: round(a[int(q * (len(a) - 1))], 3) if a else None  # noqa: E731
    out.update({"threes_beyond": round(b / len(th), 4), "twos_inside": round(inside / len(tw), 4) if tw else None,
                "arc_p01": pct(arc_d, 0.01), "corner_p01": pct(cor, 0.01), "line": geometry(lbl),
                "located_share": round((len(th) + len(tw)) / len(shots), 4) if shots else None})
    out["pass"] = out["threes_beyond"] >= 0.99 and (out["located_share"] or 0) >= 0.95
    return out
